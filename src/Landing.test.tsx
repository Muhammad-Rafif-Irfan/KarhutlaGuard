// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

afterEach(cleanup)
import { Landing } from './Landing'

describe('KarhutlaGuard landing page', () => {
  it('shows the project intro and withholds unverified benchmark metrics', () => {
    render(<Landing onStart={() => undefined} />)

    expect(screen.getByRole('heading', { name: /forest fire intelligence/i })).toBeTruthy()
    expect(screen.getByText(/results unavailable/i)).toBeTruthy()
    expect(screen.getByText(/no measured model results/i)).toBeTruthy()
  })

  it('opens the demo when Start Demo is selected', () => {
    const onStart = vi.fn()
    render(<Landing onStart={onStart} />)

    fireEvent.click(screen.getByRole('button', { name: /start demo/i }))

    expect(onStart).toHaveBeenCalledOnce()
  })
})
