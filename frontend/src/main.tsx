import '@fontsource-variable/anek-devanagari/wght.css'
import '@fontsource-variable/anek-latin/standard.css'
import { MotionConfig } from 'motion/react'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import './styles.css'
import { applySavedTheme } from './theme'

applySavedTheme()
createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      <App />
    </MotionConfig>
  </StrictMode>,
)
