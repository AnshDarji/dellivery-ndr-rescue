import '@fontsource-variable/anek-devanagari'
import '@fontsource-variable/anek-latin'
import '@fontsource-variable/anek-tamil'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Chat } from './Chat'
import { Console } from './Console'
import { Landing } from './Landing'
import { Proof } from './Proof'
import './style.css'

const [page, id] = location.pathname.split('/').filter(Boolean)

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {page === 'chat' && id ? <Chat id={id} /> : page === 'console' ? <Console /> : page === 'proof' ? <Proof /> : <Landing />}
  </StrictMode>,
)
