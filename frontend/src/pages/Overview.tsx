import { RecentReports } from './Reports'
import { Link } from 'react-router'
import { Readiness } from '../components/Readiness'

export function Overview() {
  return (
    <>
      <p className="eyebrow">Your attention intelligence workspace</p>
      <h1 className="page-title">Overview</h1>
      <section className="intro-section" aria-labelledby="intro-title">
        <span className="phase-tag">crowdTap / Phase 18</span>
        <h2 id="intro-title" className="intro-title">Understand attention.<br />Discover trends.<br /><span className="text-teal-700">Forecast momentum.</span></h2>
        <p className="mt-5 max-w-xl text-base leading-7 text-slate-600">crowdTap is being built to explore public interest through Wikipedia article pageviews. Follow how attention changes, compare topics and investigate what comes next.</p>
        <p className="mt-4 max-w-xl text-sm leading-6 text-slate-500">Search English Wikipedia and select a specific article in Trend Explorer. Retrieve daily pageviews and prepare a saved dataset with coverage and quality details. Explore daily views, trailing averages and descriptive metrics from the saved dataset.</p>
        <Link className="button-primary mt-6 inline-flex" to="/trend-explorer">Explore the workspace <span aria-hidden="true">→</span></Link>
      </section>
      <RecentReports completed />
      <div className="overview-bottom">
        <Readiness />
        <section aria-labelledby="perspective-title" className="perspective-section">
          <p className="eyebrow">The data perspective</p>
          <h2 id="perspective-title" className="mt-2 text-lg font-semibold">Attention is a signal.</h2>
          <p className="mt-3 text-sm leading-6 text-slate-600">Pageviews measure visits to articles, not unique people. Public attention does not equal sentiment, sales or product usage.</p>
          <div className="mt-5 border-t border-slate-200 pt-4 text-xs leading-6 text-slate-500">Planned source: Wikipedia article pageviews<br />Article search and daily pageview retrieval are available.</div>
        </section>
      </div>
    </>
  )
}
