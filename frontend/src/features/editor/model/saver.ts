import { api, ApiError, type Outline } from "../../../api/client";

export type SaveState = "saved" | "saving" | "retrying" | "conflict";

const DELAY = 600;
const RETRY = 4000;

/** Saves outlines shortly after each change, one request at a time, and retries on failure. */
export class Saver {
  private waiting: Outline[] | null = null;
  private timer: ReturnType<typeof setTimeout> | undefined;
  private running: Promise<void> | null = null;
  state: SaveState = "saved";
  onState: (state: SaveState) => void = () => {};

  constructor(
    private readonly id: string,
    private version: number,
  ) {}

  save(outlines: Outline[]) {
    if (this.state === "conflict") return;
    this.waiting = outlines;
    this.setState("saving");
    clearTimeout(this.timer);
    this.timer = setTimeout(() => void this.flush(), DELAY);
  }

  /** Saves now. Resolves to false if the changes couldn't be saved. */
  async flush(): Promise<boolean> {
    clearTimeout(this.timer);
    while (this.running) await this.running;
    if (!this.waiting) return this.state === "saved";
    this.running = this.send(this.waiting);
    await this.running;
    return this.waiting ? this.flushAfterChange() : this.state === "saved";
  }

  /** The outlines now on the server, after they were loaded again. */
  reset(version: number) {
    this.version = version;
  }

  private flushAfterChange(): Promise<boolean> | boolean {
    return this.state === "retrying" ? false : this.flush();
  }

  private async send(outlines: Outline[]): Promise<void> {
    this.waiting = null;
    try {
      this.version = (await api.saveOutlines(this.id, this.version, outlines)).version;
      this.setState(this.waiting ? "saving" : "saved");
    } catch (error) {
      if (error instanceof ApiError && error.status === 409 && !(await this.alreadySaved(outlines)))
        this.setState("conflict");
      else if (error instanceof ApiError && error.status === 404) this.setState("conflict");
      else if (!(error instanceof ApiError && error.status === 409)) {
        this.waiting ??= outlines;
        this.setState("retrying");
        clearTimeout(this.timer);
        this.timer = setTimeout(() => void this.flush(), RETRY);
      }
    } finally {
      this.running = null;
    }
  }

  /** True if an earlier attempt did arrive and only its answer was lost. */
  private async alreadySaved(outlines: Outline[]): Promise<boolean> {
    try {
      const drawing = await api.getDrawing(this.id);
      if (JSON.stringify(drawing.outlines) !== JSON.stringify(outlines)) return false;
      this.version = drawing.outlines_version;
      this.setState(this.waiting ? "saving" : "saved");
      return true;
    } catch {
      return false;
    }
  }

  private setState(state: SaveState) {
    this.state = state;
    this.onState(state);
  }
}
