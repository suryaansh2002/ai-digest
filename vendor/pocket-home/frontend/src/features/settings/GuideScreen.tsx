import { useMemo } from 'react';
import guideSource from '../../../../docs/GUIDE.md?raw';
import { parseMarkdown, type Inline } from '../../lib/markdown';

function Inl({ parts }: { parts: Inline[] }) {
  return (
    <>
      {parts.map((p, i) =>
        p.kind === 'bold' ? (
          <strong key={i}>{p.text}</strong>
        ) : p.kind === 'italic' ? (
          <em key={i}>{p.text}</em>
        ) : p.kind === 'code' ? (
          <code key={i} className="bg-ink/10 px-1 font-mono text-[0.9em]">
            {p.text}
          </code>
        ) : (
          <span key={i}>{p.text}</span>
        ),
      )}
    </>
  );
}

/** The in-app guide: renders docs/GUIDE.md. Edit that file to change it. */
export function GuideScreen({ onClose }: { onClose: () => void }) {
  const blocks = useMemo(() => parseMarkdown(guideSource), []);
  const sections = blocks.filter((b) => b.kind === 'heading' && b.level === 2);
  return (
    <div
      className="h-full overflow-y-auto p-4"
      style={{
        paddingTop: 'calc(env(safe-area-inset-top) + 16px)',
        paddingBottom: 'calc(env(safe-area-inset-bottom) + 16px)',
      }}
    >
      <div className="mx-auto max-w-2xl">
        <div className="mb-3 flex items-center justify-between">
          <span className="font-pixel text-sm opacity-70">Guide</span>
          <button className="pixel-btn" onClick={onClose}>
            Back
          </button>
        </div>
        <article className="pixel-panel space-y-3 p-4 text-sm leading-relaxed">
          {blocks.map((b, i) => {
            if (b.kind === 'heading') {
              if (b.level === 1)
                return (
                  <h1 key={i} id={b.id} className="font-pixel text-2xl">
                    {b.text}
                  </h1>
                );
              if (b.level === 2)
                return (
                  <h2 key={i} id={b.id} className="pt-3 font-pixel text-xl">
                    {b.text}
                  </h2>
                );
              return (
                <h3 key={i} id={b.id} className="pt-1 font-pixel text-lg">
                  {b.text}
                </h3>
              );
            }
            if (b.kind === 'paragraph')
              return (
                <p key={i}>
                  <Inl parts={b.inline} />
                </p>
              );
            if (b.kind === 'rule') return <hr key={i} className="border-ink/30" />;
            if (b.kind === 'list') {
              const L = b.ordered ? 'ol' : 'ul';
              return (
                <L key={i} className={`space-y-1 pl-5 ${b.ordered ? 'list-decimal' : 'list-disc'}`}>
                  {b.items.map((it, j) => (
                    <li key={j}>
                      <Inl parts={it} />
                    </li>
                  ))}
                </L>
              );
            }
            return (
              <div key={i} className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr>
                      {b.header.map((h, j) => (
                        <th key={j} className="border-b-2 border-ink px-2 py-1 font-pixel">
                          <Inl parts={h} />
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {b.rows.map((r, j) => (
                      <tr key={j} className="odd:bg-ink/5">
                        {r.map((c, k) => (
                          <td key={k} className="px-2 py-1 align-top">
                            <Inl parts={c} />
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          })}
        </article>
        <nav aria-label="Guide sections" className="mt-3 flex flex-wrap gap-2 text-xs">
          {sections.map(
            (s) =>
              s.kind === 'heading' && (
                <a
                  key={s.id}
                  href={`#${s.id}`}
                  className="underline"
                  onClick={(e) => {
                    e.preventDefault();
                    document.getElementById(s.id)?.scrollIntoView({ behavior: 'smooth' });
                  }}
                >
                  {s.text}
                </a>
              ),
          )}
        </nav>
      </div>
    </div>
  );
}
