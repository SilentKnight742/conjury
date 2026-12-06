import { Route, Routes } from 'react-router'
import { ConnectRoute } from './screens/ConnectRoute'
import { EventInspectorRoute, GapLogRoute } from './screens/DevScreens'
import { Home } from './screens/Home'
import { NewSpace } from './screens/NewSpace'
import { NodeRoute } from './screens/NodeScreen'
import { SpaceRoute } from './screens/SpaceScreen'

export function App() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/new" element={<NewSpace />} />
      <Route path="/spaces/:space" element={<SpaceRoute />} />
      <Route path="/spaces/:space/connect" element={<ConnectRoute />} />
      <Route path="/spaces/:space/nodes/:node" element={<NodeRoute />} />
      <Route path="/spaces/:space/dev/gaps" element={<GapLogRoute />} />
      <Route path="/spaces/:space/dev/events" element={<EventInspectorRoute />} />
    </Routes>
  )
}
