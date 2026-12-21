/** Page-local freshness only, never stored on disk or shared across an auth epoch. */
export class VisitFreshness {
  private epoch = -1
  private until = 0
  constructor(private ttl: number, private now: () => number = Date.now) {}
  fresh(epoch: number): boolean { return this.epoch === epoch && this.now() < this.until }
  mark(epoch: number): void { this.epoch = epoch; this.until = this.now() + this.ttl }
  clear(): void { this.epoch = -1; this.until = 0 }
}
