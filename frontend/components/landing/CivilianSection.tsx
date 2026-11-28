import Link from 'next/link';
import { LivingPortraitPlayer } from '@/components/memorial/LivingPortraitPlayer';
import { RevealSection } from '@/components/landing/RevealSection';
import { BookIcon, ClockIcon, PhotoIcon, SparkIcon } from '@/components/ui/icons';

const POINTS = [
  { Icon: BookIcon, text: 'Their story, in the family’s own words' },
  { Icon: ClockIcon, text: 'A life timeline of the moments that mattered' },
  { Icon: PhotoIcon, text: 'Family photographs, kept together in one place' },
];

/**
 * Civilian memorial, right after the veteran's living portrait on the same canvas.
 * Mirrors that layout (text left, framed portrait right) so the two read as one chapter.
 */
export function CivilianSection() {
  return (
    <RevealSection
      id="every-life"
      aria-labelledby="civilian-title"
      className="relative scroll-mt-16 bg-canvas text-ink overflow-hidden py-chapter"
    >
      {/* Warm light behind the portrait */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute left-1/2 md:left-[66%] bottom-[-160px] md:bottom-auto md:top-1/2 md:-translate-y-1/2 w-[1100px] md:w-[820px] h-[640px] -translate-x-1/2 rounded-[50%] glow-bronze blur-[48px]"
      />

      <div className="content-1000 relative grid md:grid-cols-[1fr_auto] items-center gap-10 md:gap-16">
        <div className="flex flex-col items-center text-center md:items-start md:text-left">
          <h2 id="civilian-title" data-reveal className="type-heading max-w-[520px] text-balance">
            Every life, remembered as it was lived
          </h2>
          <p data-reveal className="type-support text-muted max-w-[460px] mt-4">
            Not only for those who served. A teacher, a mother, a neighbor — the stories, places and faces
            that made them who they were.
          </p>
          <ul data-reveal className="flex flex-col gap-3 mt-6 list-none text-left">
            {POINTS.map(({ Icon, text }) => (
              <li key={text} className="flex items-center gap-3 type-body text-ink">
                <Icon className="w-6 h-6 text-bronze shrink-0" />
                {text}
              </li>
            ))}
          </ul>
          <div data-reveal className="mt-8">
            <Link href="/example/civilian" className="pill pill-dark">
              See Margaret’s memorial
            </Link>
          </div>
        </div>

        {/* Framed portrait, like a photograph on the mantelpiece */}
        <figure data-reveal className="order-last flex flex-col items-center">
          <div className="bg-white rounded-[16px] p-1.5 md:p-2 shadow-frame">
            <div className="relative w-[260px] h-[325px] md:w-[340px] md:h-[425px] rounded-[12px] overflow-hidden bg-sand">
              <LivingPortraitPlayer
                src="/images/civilian-portrait.mp4"
                poster="/images/civilian-portrait-poster.jpg"
                label="Animated portrait of Margaret, a sample civilian memorial (AI-generated demo)"
                className="absolute inset-0 w-full h-full object-cover object-center"
                sizes="340px"
              />
            </div>
          </div>
          <figcaption className="mt-4 flex items-center gap-2 type-caption text-ink">
            <SparkIcon className="w-5 h-5 text-bronze" />
            Margaret Hayes, 1941 – 2024 · sample memorial
          </figcaption>
        </figure>
      </div>
    </RevealSection>
  );
}
