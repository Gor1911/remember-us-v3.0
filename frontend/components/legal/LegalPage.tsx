import Link from 'next/link';
import { ModalProvider } from '@/app/context/ModalContext';
import { Header } from '@/components/landing/Header';
import { Footer } from '@/components/landing/Footer';
import { CreateMemorialModal } from '@/components/landing/CreateMemorialModal';
import { LegalSectionBody } from '@/components/legal/LegalBlocks';
import type { LegalDocument } from '@/components/legal/legalTypes';
import { EYEBROW, FOCUS, LINK, NOTICE_WARN, PAGE, TILE } from '@/components/ui/styles';

interface LegalPageProps {
  doc: LegalDocument;
  /** Optional warning shown above the contents, e.g. while a document is still a draft. */
  notice?: string;
  /** Optional interactive block under the notice (e.g. the cookie settings button). */
  actions?: React.ReactNode;
}

/** Calm long-read for legal documents: a ~720px measure on the canvas. */
export const LegalPage = ({ doc, notice, actions }: LegalPageProps) => (
  <ModalProvider>
    <Header />
    <main id="main" className={`${PAGE} md:pt-32 md:pb-28`}>
      <div className="w-[min(100%-32px,720px)] mx-auto">
        <h1 className="type-heading">{doc.title}</h1>
        <p className="mt-4 type-caption text-muted">
          {doc.effectiveDate && <>Effective: {doc.effectiveDate} · </>}
          Last updated: {doc.lastUpdated ?? '—'}
        </p>
        {doc.related && (
          <p className="mt-2 type-caption text-muted">
            See also:{' '}
            {doc.related.map((r, i) => (
              <span key={r.href}>
                {i > 0 && ' · '}
                <Link href={r.href} className={LINK}>{r.label}</Link>
              </span>
            ))}
          </p>
        )}

        {notice && (
          <div role="note" className={`${NOTICE_WARN} mt-8 font-medium`}>
            {notice}
          </div>
        )}

        {actions && <div className="mt-8">{actions}</div>}

        <nav aria-label="Table of contents" className={`${TILE} mt-10`}>
          <h2 className={`${EYEBROW} mb-4`}>Contents</h2>
          <ol className="flex flex-col gap-2 list-decimal pl-5 marker:text-muted type-body">
            {doc.sections.map((s) => (
              <li key={s.id}>
                <a
                  href={`#${s.id}`}
                  className={`text-ink underline-offset-4 decoration-ink/30 hover:underline rounded-sm ${FOCUS}`}
                >
                  {s.title}
                </a>
              </li>
            ))}
          </ol>
        </nav>

        <div className="mt-14 flex flex-col gap-12">
          {doc.sections.map((s, i) => (
            <section key={s.id} id={s.id} className="scroll-mt-24">
              <h2 className="type-card-heading">
                {i + 1}. {s.title}
              </h2>
              <LegalSectionBody section={s} />
            </section>
          ))}
        </div>

        {doc.closingNote && (
          <aside aria-label="Important notice" className={`${TILE} mt-14 flex flex-col gap-3`}>
            <h2 className={EYEBROW}>Important notice</h2>
            {doc.closingNote.map((p) => (
              <p key={p} className="type-body text-muted">
                {p}
              </p>
            ))}
          </aside>
        )}
      </div>
    </main>
    <Footer />
    <CreateMemorialModal />
  </ModalProvider>
);
