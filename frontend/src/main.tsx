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
import { Desk } from './Console'
import { Frame } from './Frame'
import { Landing } from './Landing'
import { Proof } from './Proof'
import { Results } from './Results'
import { watchBoxes } from './motion'
import './style.css'
import './controls.css'
import './motion.css'

const [page, id] = location.pathname.split('/').filter(Boolean)
const titles: Record<string, string> = { chat: 'Your delivery', today: 'Today', cities: 'Cities', city: 'City', console: 'Orders', results: 'Results', proof: 'Tests' }
document.title = titles[page] ? `${titles[page]}, NDR Rescue` : 'NDR Rescue: failed delivery, fixed in one chat'

const root = document.getElementById('root')!
watchBoxes(root)
createRoot(root).render(
  <StrictMode>
    {page === 'chat' && id ? <Frame><Chat id={id} /></Frame> : page === 'console' ? <Frame team><Desk /></Frame>
      : page === 'today' ? <Frame team><Today /></Frame> : page === 'cities' ? <Frame team><CitiesPage /></Frame>
      : page === 'city' && id ? <Frame team><CityPage name={decodeURIComponent(id)} /></Frame>
      : page === 'results' ? <Frame team><Results /></Frame> : page === 'proof' ? <Frame><Proof /></Frame> : <Frame scene={false}><Landing /></Frame>}
  </StrictMode>,
)
