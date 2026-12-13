import { Link } from 'react-router'

export function NotFound() {
  return (
    <>
      <p className="eyebrow">404</p>
      <h1 className="page-title">Page not found</h1>
      <p className="mt-4 text-slate-600">This address does not match a crowdTap page.</p>
      <Link className="button-primary mt-6 inline-flex" to="/">Back to overview</Link>
    </>
  )
}
