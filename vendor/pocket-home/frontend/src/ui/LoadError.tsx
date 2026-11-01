export function LoadError({ message, onRetry }: { message: string | null; onRetry: () => void }) {
  return (
    <div className="flex h-full flex-col items-center justify-center gap-4 p-6 text-center">
      <p role="alert" className="font-pixel text-lg">
        {message ?? "Couldn't load your room."}
      </p>
      <button type="button" className="pixel-btn" onClick={onRetry}>
        Try again
      </button>
    </div>
  );
}
