import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// jsdom doesn't implement scrolling; the chat thread scrolls to the newest message.
Element.prototype.scrollIntoView = function scrollIntoView() {}
window.scrollTo = () => {}

afterEach(() => {
  cleanup()
  localStorage.clear()
})
