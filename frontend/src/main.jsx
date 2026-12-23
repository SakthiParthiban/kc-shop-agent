import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.jsx'
import Admin from './Admin.jsx'

// The admin panel lives at /#admin, so no server rewrite is needed.
createRoot(document.getElementById('root')).render(
  <StrictMode>
    {window.location.hash === '#admin' ? <Admin /> : <App />}
  </StrictMode>,
)