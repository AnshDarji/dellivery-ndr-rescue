import '@fontsource-variable/anek-devanagari'
import '@fontsource-variable/anek-tamil'
import '@fontsource-variable/wix-madefor-display'
import '@fontsource-variable/wix-madefor-text'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Chat } from './Chat'
import { Console } from './Console'
import { Landing } from './Landing'
import { Proof } from './Proof'
import './style.css'

const [page, id] = location.pathname.split('/').filter(Boolean)

document.title = { chat: 'Your delivery chat', console: 'Ops console', proof: 'Proof' }[page as string]?.concat(', NDR Rescue') ?? 'NDR Rescue: failed delivery, fixed in one chat'

if (page) document.body.className = 'inside'  // working pages: bright glass over the photograph

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {page === 'chat' && id ? <Chat id={id} /> : page === 'console' ? <Console /> : page === 'proof' ? <Proof /> : <Landing />}
  </StrictMode>,
)
