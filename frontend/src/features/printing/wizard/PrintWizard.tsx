import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, errorMessage, type Profile, type Slice } from "../../../api/client";
import { useServerEvents } from "../../../api/events";
import { type Choice, firstChoice, rememberProfile, resolveChoice } from "../../profiles/profileChoice";
import { BedStep } from "./BedStep";
import { CheckStep } from "./CheckStep";
import { ChooseStep } from "./ChooseStep";
import { StepTitle } from "./StepTitle";
import { usePrinter } from "./usePrinter";

interface Props {
  cutterId: string;
  onClose(): void;
}

/** Prints a saved cutter: choose a profile, check the calculated print, and confirm the bed. */
export function PrintWizard({ cutterId, onClose }: Props) {
  const { t } = useTranslation();
  const dialog = useRef<HTMLDialogElement>(null);
  const [step, setStep] = useState<"choose" | "check" | "bed">("choose");
  const [profiles, setProfiles] = useState<Profile[] | null>(null);
  // Null until something is picked here
  const [choice, setChoice] = useState<Choice | null>(null);
  // The profile that the print is calculated with
  const [picked, setPicked] = useState<Profile | null>(null);
  const [slice, setSlice] = useState<Slice | null>(null);
  // The slice on screen. Late answers about another one are ignored.
  const current = useRef<string | null>(null);
  const attempt = useRef(0);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const printer = usePrinter();

  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal();
  }, []);

  const loadProfiles = useCallback(() => {
    api.listProfiles().then(setProfiles, (e) => setError(errorMessage(e)));
  }, []);
  useEffect(loadProfiles, [loadProfiles]);

  function backToChoice(problem: string | null = null) {
    attempt.current++;
    current.current = null;
    setSlice(null);
    setError(problem);
    setStep("choose");
  }

  function show(found: Slice) {
    if (current.current !== found.id) return;
    // What the user has seen must be what gets printed
    if (found.outdated) backToChoice(t("wizard.changed"));
    // A finished one doesn't go back to slicing, so that answer is only late
    else setSlice((shown) => (shown && shown.state !== "slicing" ? shown : found));
  }

  function refresh() {
    const id = current.current;
    if (id)
      api.getSlice(id).then(show, (e) => {
        if (current.current === id) backToChoice(errorMessage(e));
      });
  }
  useServerEvents("slice", (id) => {
    if (id === null || id === current.current) refresh();
  });
  useServerEvents("cutter", (id) => {
    if (id === null || id === cutterId) refresh();
  });
  useServerEvents("profile", () => {
    loadProfiles();
    refresh();
  });

  async function calculate(profile: Profile) {
    const mine = ++attempt.current;
    current.current = null;
    setPicked(profile);
    setSlice(null);
    setError(null);
    setStep("check");
    rememberProfile(profile.id);
    try {
      const started = await api.slice(cutterId, profile.id);
      if (mine !== attempt.current) return;
      current.current = started.id;
      show(started);
      refresh(); // it may have finished before the lines above
    } catch (e) {
      if (mine === attempt.current) setError(errorMessage(e));
    }
  }

  async function start() {
    if (!picked) return;
    setError(null);
    setStarting(true);
    try {
      await api.print(cutterId, picked.id);
      window.location.hash = "#/prints";
    } catch (e) {
      setError(errorMessage(e));
      setStarting(false);
      printer.reload();
    }
  }

  const chosen = profiles && resolveChoice(profiles, choice ?? firstChoice(profiles));
  const failed = slice?.state === "failed" || (error !== null && !slice);
  const status = printer.status;
  const cancel = (
    <button type="button" disabled={starting} onClick={onClose}>
      {t("wizard.cancel")}
    </button>
  );

  return (
    <dialog
      ref={dialog}
      className="wizard"
      aria-labelledby="wizard-title"
      onCancel={(event) => {
        if (starting) event.preventDefault();
      }}
      onClose={onClose}
    >
      <StepTitle key={step}>{t(`wizard.title.${step}`)}</StepTitle>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {step === "choose" && (
        <ChooseStep
          profiles={profiles}
          chosen={chosen}
          cancel={cancel}
          onChoice={setChoice}
          onCalculate={(profile) => void calculate(profile)}
        />
      )}

      {step === "check" && picked && (
        <CheckStep
          picked={picked}
          slice={slice}
          failed={failed}
          status={status}
          cancel={cancel}
          onBack={() => backToChoice()}
          onRetry={() => void calculate(picked)}
          onContinue={() => setStep("bed")}
          onClose={onClose}
        />
      )}

      {step === "bed" && (
        <BedStep
          status={status}
          starting={starting}
          cancel={cancel}
          onBack={() => {
            setError(null);
            setStep("check");
          }}
          onStart={() => void start()}
        />
      )}
    </dialog>
  );
}
