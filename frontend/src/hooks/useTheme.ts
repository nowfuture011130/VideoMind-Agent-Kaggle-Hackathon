import { useEffect, useState } from 'react'

export type Theme = 'light' | 'dark'

const STORAGE_KEY = 'videomind-color-theme'
const SYSTEM_QUERY = '(prefers-color-scheme: dark)'

function getSystemTheme(): Theme {
  return window.matchMedia(SYSTEM_QUERY).matches ? 'dark' : 'light'
}

function getInitialTheme(): Theme {
  let saved: string | null = null
  try {
    saved = window.localStorage.getItem(STORAGE_KEY)
  } catch {
    return getSystemTheme()
  }
  return saved === 'light' || saved === 'dark' ? saved : getSystemTheme()
}

function applyTheme(theme: Theme) {
  document.documentElement.classList.toggle('dark', theme === 'dark')
  document.documentElement.dataset.theme = theme
  document.documentElement.style.colorScheme = theme
}

export function useTheme() {
  const [theme, setTheme] = useState<Theme>(getInitialTheme)

  useEffect(() => {
    applyTheme(theme)
  }, [theme])

  useEffect(() => {
    const media = window.matchMedia(SYSTEM_QUERY)
    const handleSystemChange = (event: MediaQueryListEvent) => {
      let saved: string | null = null
      try {
        saved = window.localStorage.getItem(STORAGE_KEY)
      } catch {
        // Storage unavailable means system preference remains authoritative.
      }
      if (saved === null) {
        setTheme(event.matches ? 'dark' : 'light')
      }
    }
    media.addEventListener('change', handleSystemChange)
    return () => media.removeEventListener('change', handleSystemChange)
  }, [])

  const toggleTheme = () => {
    setTheme((current) => {
      const next = current === 'dark' ? 'light' : 'dark'
      try {
        window.localStorage.setItem(STORAGE_KEY, next)
      } catch {
        // The current session can still switch themes without persistence.
      }
      return next
    })
  }

  return { theme, toggleTheme }
}
