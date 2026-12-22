import type { Print } from "../../../api/client";
import { cutterHref } from "../../../shared/links";

export function CutterName({ print }: { print: Print }) {
  return print.cutter_id ? (
    <a href={cutterHref(print.cutter_id)}>{print.cutter_name}</a>
  ) : (
    <>{print.cutter_name}</>
  );
}
