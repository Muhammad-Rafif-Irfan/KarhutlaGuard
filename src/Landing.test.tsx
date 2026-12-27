// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

afterEach(cleanup)
import { Landing } from './Landing'

describe('KarhutlaGuard landing page', () => {
  it('shows the project intro and supplied benchmark comparisons', () => {
    render(<Landing onStart={() => undefined} />)

    expect(screen.getByRole('heading', { name: /forest fire intelligence/i })).toBeTruthy()
    expect(screen.getByRole('heading', { name: /what the benchmarks tell us/i })).toBeTruthy()
    expect(screen.getByText(/CRC Sparse is the lightest/i)).toBeTruthy()
    expect(screen.getByText(/LSTM has lower RMSE than CRC Sparse in the T\+7 results/i)).toBeTruthy()
    expect(screen.getAllByRole('img', { name: /benchmark chart/i })).toHaveLength(4)
  })

  it('opens the demo when Start Demo is selected', () => {
    const onStart = vi.fn()
    render(<Landing onStart={onStart} />)
    fireEvent.click(screen.getByRole('button', { name: /start demo/i }))
    expect(onStart).toHaveBeenCalledOnce()
  })
})
