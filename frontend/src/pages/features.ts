export const features = [
  { path: 'trend-explorer', title: 'Trend Explorer', description: 'Explore historical Wikipedia pageviews to understand how attention changes over time.' },
  { path: 'compare', title: 'Compare', description: 'Compare public attention across topics over a shared period.' },
  { path: 'forecasting', title: 'Forecasting', description: 'Explore possible future attention patterns with forecasts and uncertainty estimates.' },
  { path: 'anomaly-detection', title: 'Anomaly Detection', description: 'Identify unusual shifts and spikes in attention relative to a topic’s usual pattern.' },
  { path: 'trend-lifecycle', title: 'Trend Lifecycle', description: 'Inspect baseline direction, spike retention and weekly seasonality in a saved dataset.' },
  { path: 'event-intelligence', title: 'Event Intelligence', description: 'Explore how events align with changes in public attention, without assuming causation.' },
  { path: 'discover', title: 'Discover', description: 'Rank spikes and sustained momentum across monitored Wikipedia articles.' },
  { path: 'reports', title: 'Reports', description: 'Bring findings together in clear, shareable analytical reports.' },
] as const
