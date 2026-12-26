import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './styles/base.css'
import App from './App.jsx'
import { temaSalvo } from './context/ThemeContext.jsx'

document.documentElement.setAttribute('data-theme', temaSalvo())

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
