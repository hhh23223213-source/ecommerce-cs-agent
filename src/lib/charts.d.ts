export {}

interface ChartsResult {
  legend: Element | null
}

interface ChartsApi {
  line(el: HTMLElement, options: object): ChartsResult
  bars(el: HTMLElement, options: object): ChartsResult | void
  barList(el: HTMLElement, rows: object[], options?: object): ChartsResult | { svg: SVGSVGElement | null }
  ring(el: HTMLElement, options: object): ChartsResult | void
  fmt: {
    int(value: number): string
    dec(digits: number): (value: number) => string
    pct(digits?: number): (value: number) => string
    money(currency?: string, digits?: number): (value: number) => string
    compact(value: number): string
  }
}

declare global {
  interface Window {
    Charts: ChartsApi
  }
}
