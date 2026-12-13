interface Props { message: string; onRetry?: () => void }

export function ErrorNotice({ message, onRetry }: Props) {
  return (
    <div role="alert" className="mt-5 rounded-md border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
      <p>{message}</p>
      {onRetry && <button className="button-secondary mt-3" onClick={onRetry}>Try again</button>}
    </div>
  )
}
