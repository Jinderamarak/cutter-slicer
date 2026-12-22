import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { Trans, useTranslation } from "react-i18next";
import { api, errorMessage, type PrinterStatus, type Profile, type Slice } from "./api";
import { Details } from "./Details";
import { useServerEvents } from "./events";
import { formatDuration, formatNozzle, formatNumber } from "./links";
import { type Choice, firstChoice, rememberProfile, resolveChoice } from "./profileChoice";
import { serverText } from "./serverText";

const CHECK_SECONDS = 10;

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
        <>
          {profiles?.length === 0 && (
            <p>
              <Trans i18nKey="wizard.noProfiles" components={{ a: <a href="#/profiles" /> }} />
            </p>
          )}
          {chosen && chosen.materials.length > 0 && (
            <Options
              label={t("profiles.material")}
              options={chosen.materials.map((m) => ({ key: m, text: m }))}
              picked={chosen.material}
              onPick={(material) =>
                setChoice({ material, nozzle: chosen.nozzle, profileId: chosen.profile?.id ?? null })
              }
            />
          )}
          {chosen && chosen.nozzles.length > 0 && (
            <Options
              label={t("profiles.nozzle")}
              options={chosen.nozzles.map((n) => ({ key: n, text: formatNozzle(n) }))}
              picked={chosen.nozzle}
              onPick={(nozzle) =>
                setChoice({
                  material: chosen.material,
                  nozzle,
                  profileId: chosen.profile?.id ?? null,
                })
              }
            />
          )}
          {chosen && chosen.matching.length > 1 && (
            <Options
              label={t("wizard.profile")}
              options={chosen.matching.map((p) => ({ key: p.id, text: p.name }))}
              picked={chosen.profile?.id ?? null}
              onPick={(profileId) =>
                setChoice({ material: chosen.material, nozzle: chosen.nozzle, profileId })
              }
            />
          )}
          {chosen?.profile?.warning && (
            <p className="warning">{serverText(chosen.profile.warning)}</p>
          )}
          <div className="row">
            {cancel}
            <button
              className="primary"
              disabled={!chosen?.profile}
              onClick={() => chosen?.profile && void calculate(chosen.profile)}
            >
              {t("wizard.calculate")}
            </button>
          </div>
        </>
      )}

      {step === "check" && picked && (
        <>
          {slice?.state === "failed" && slice.error && (
            <p className="error" role="alert">
              {serverText(slice.error)}
            </p>
          )}
          <Summary profile={picked} slice={slice?.state === "done" ? slice : null} />
          {!failed && slice?.state !== "done" && (
            <div role="status">
              <p>{t("wizard.calculating")}</p>
              <progress aria-label={t("wizard.calculating")} />
            </div>
          )}
          {slice?.state === "done" && <PrinterMessage status={status} />}
          <div className="row">
            {status?.configured !== false && cancel}
            <button onClick={() => backToChoice()}>{t("wizard.back")}</button>
            {failed ? (
              <button className="primary" onClick={() => void calculate(picked)}>
                {t("wizard.tryAgain")}
              </button>
            ) : status && !status.configured ? (
              <button className="primary" disabled={slice?.state !== "done"} onClick={onClose}>
                {t("wizard.close")}
              </button>
            ) : (
              <button
                className="primary"
                disabled={slice?.state !== "done" || !status?.ready}
                onClick={() => setStep("bed")}
              >
                {t("wizard.continue")}
              </button>
            )}
          </div>
        </>
      )}

      {step === "bed" && (
        <>
          <p>{t("wizard.bedHint")}</p>
          <PrinterMessage status={status} />
          <div className="row">
            {cancel}
            <button
              disabled={starting}
              onClick={() => {
                setError(null);
                setStep("check");
              }}
            >
              {t("wizard.back")}
            </button>
            <button
              className="primary"
              disabled={starting || !status?.ready}
              onClick={(event) => {
                // The second half of a double click on "Continue" must not start the printer
                if (event.detail <= 1) void start();
              }}
            >
              {starting ? t("wizard.starting") : t("wizard.start")}
            </button>
          </div>
        </>
      )}
    </dialog>
  );
}

/** Takes the focus at each step, so that it is read out and Enter doesn't press anything. */
function StepTitle({ children }: { children: ReactNode }) {
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => title.current?.focus(), []);
  return (
    <h2 id="wizard-title" ref={title} tabIndex={-1}>
      {children}
    </h2>
  );
}

interface OptionsProps<T> {
  label: string;
  options: { key: T; text: string }[];
  picked: T | null;
  onPick(key: T): void;
}

function Options<T extends string | number>({ label, options, picked, onPick }: OptionsProps<T>) {
  return (
    <div role="group" aria-label={label}>
      <h3>{label}</h3>
      <div className="row">
        {options.map(({ key, text }) => (
          <button key={key} aria-pressed={key === picked} onClick={() => onPick(key)}>
            {text}
          </button>
        ))}
      </div>
    </div>
  );
}

function Summary({ profile, slice }: { profile: Profile; slice: Slice | null }) {
  const { t } = useTranslation();
  const rows: [string, string][] = [
    [t("profiles.material"), profile.material],
    [t("profiles.nozzle"), formatNozzle(profile.nozzle_mm)],
    [t("wizard.profile"), profile.name],
  ];
  if (slice) {
    const { print_seconds: seconds, filament_g: grams, filament_mm: length } = slice;
    const unknown = t("wizard.unknown");
    rows.push(
      [t("wizard.time"), seconds === null ? unknown : formatDuration(seconds)],
      [
        t("wizard.weight"),
        grams === null ? unknown : t("wizard.grams", { value: formatNumber(grams, 1) }),
      ],
      [
        t("wizard.length"),
        length === null ? unknown : t("wizard.metres", { value: formatNumber(length / 1000, 2) }),
      ],
    );
  }
  return (
    <dl>
      {rows.map(([name, value]) => (
        <div key={name}>
          <dt>{name}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function PrinterMessage({ status }: { status: PrinterStatus | null }) {
  const { t } = useTranslation();
  if (!status) return null;
  if (!status.configured) return <p className="quiet">{t("wizard.noPrinter")}</p>;
  if (!status.message) return null;
  return (
    <div className={status.ready ? "quiet" : "warning"}>
      {serverText(status.message)}{" "}
      {!status.ready && <a href="#/prints">{t("wizard.showPrints")}</a>}
      <Details text={status.details} />
    </div>
  );
}

/** Whether a print can be sent, checked again from time to time. */
function usePrinter() {
  const [status, setStatus] = useState<PrinterStatus | null>(null);
  const reload = useCallback(() => {
    api.printer().then(setStatus, () => setStatus(null));
  }, []);
  useEffect(() => {
    reload();
    const timer = setInterval(reload, CHECK_SECONDS * 1000);
    return () => clearInterval(timer);
  }, [reload]);
  useServerEvents("print", () => {
    // While something is printing this comes every few seconds, and the timer is enough
    if (status?.ready) reload();
  });
  return { status, reload };
}
