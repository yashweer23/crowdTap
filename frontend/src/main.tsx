import { EventIntelligence } from './pages/EventIntelligence'
import { Reports } from './pages/Reports'
import { TrendLifecycle } from './pages/TrendLifecycle'
import { Forecasting } from './pages/Forecasting'
import { AnomalyDetection } from './pages/AnomalyDetection'
import { Compare } from './pages/Compare'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router'
import { AppLayout } from './layouts/AppLayout'
import { Similarity } from './pages/Similarity'
import { Discover } from './pages/Discover'
import { NotFound } from './pages/NotFound'
import { TrendExplorer } from './pages/TrendExplorer'
import { Overview } from './pages/Overview'
import './styles.css'

createRoot(document.getElementById('root')!).render(
  <BrowserRouter>
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<Overview />} />
        <Route path="trend-explorer" element={<TrendExplorer />} />
        <Route path="compare" element={<Compare />} />
        <Route path="trend-lifecycle" element={<TrendLifecycle />} />
        <Route path="forecasting" element={<Forecasting />} />
        <Route path="anomaly-detection" element={<AnomalyDetection />} />
        <Route path="event-intelligence" element={<EventIntelligence />} />
        <Route path="reports/:id?" element={<Reports />} />
        <Route path="similarity" element={<Similarity />} />
        <Route path="discover" element={<Discover />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  </BrowserRouter>,
)
