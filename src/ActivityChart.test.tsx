// @vitest-environment jsdom
import { render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ActivityChart } from './ActivityChart'

afterEach(() => {
  vi.unstubAllGlobals()
})

beforeEach(() => {
  vi.stubGlobal('ResizeObserver', class {
    constructor(private readonly callback: ResizeObserverCallback) {}
    observe(target: Element) {
      const entry = { target, contentRect: { width: 600, height: 235 } as DOMRectReadOnly } as ResizeObserverEntry
      this.callback([entry], this as unknown as ResizeObserver)
    }
    unobserve() {}
    disconnect() {}
  })
})

describe('synthetic activity chart', () => {
  it('labels arbitrary fixture values and exposes an accessible chart description', () => {
    render(<ActivityChart data={[{ name: 'Riau', value: 0.63 }]} />)

    expect(screen.getByRole('img', { name: /synthetic activity index chart/i })).toBeTruthy()
    expect(screen.getByText(/arbitrary unitless fixture values/i)).toBeTruthy()
  })
})
