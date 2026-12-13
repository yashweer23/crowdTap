interface Props { title: string; description: string }

export function ComingSoon({ title, description }: Props) {
  return (
    <>
      <p className="eyebrow">Workspace</p>
      <h1 className="page-title">{title}</h1>
      <p className="mt-3 max-w-2xl text-base leading-7 text-slate-600">{description}</p>
      <section className="coming-soon">
        <span className="phase-tag">Planned capability</span>
        <h2 className="mt-5 text-2xl font-semibold tracking-tight">Coming in a later phase.</h2>
        <p className="mt-3 max-w-lg text-sm leading-6 text-slate-500">This page establishes the workspace for {title.toLowerCase()}. No data or analytical results are available yet.</p>
      </section>
    </>
  )
}
