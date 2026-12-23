import '@fontsource-variable/anek-devanagari'
import '@fontsource-variable/anek-tamil'
import '@fontsource-variable/newsreader/standard.css'
import '@fontsource-variable/newsreader/standard-italic.css'
import '@fontsource-variable/wix-madefor-display'
import '@fontsource-variable/wix-madefor-text'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Chat } from './Chat'
import { CitiesPage, CityPage, Today } from './Cities'
import { Desk, TeamOnly } from './Console'
import { Landing } from './Landing'
import { Proof } from './Proof'
import { Results } from './Results'
import './style.css'

const [page, id] = location.pathname.split('/').filter(Boolean)
const titles: Record<string, string> = { chat: 'Your delivery', today: 'Today', cities: 'Cities', city: 'City', console: 'Orders', results: 'Results', proof: 'Tests' }
document.title = titles[page] ? `${titles[page]}, NDR Rescue` : 'NDR Rescue: failed delivery, fixed in one chat'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {page === 'chat' && id ? <Chat id={id} /> : page === 'console' ? <TeamOnly><Desk /></TeamOnly>
      : page === 'today' ? <TeamOnly><Today /></TeamOnly> : page === 'cities' ? <TeamOnly><CitiesPage /></TeamOnly>
      : page === 'city' && id ? <TeamOnly><CityPage name={decodeURIComponent(id)} /></TeamOnly>
      : page === 'results' ? <TeamOnly><Results /></TeamOnly> : page === 'proof' ? <Proof /> : <Landing />}
  </StrictMode>,
)
