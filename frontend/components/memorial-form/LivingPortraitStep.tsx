import { AI_CONSENT_TEXT } from '@/components/pricing/plans';
import { CARD } from '@/components/ui/styles';
import { entryKey, type AnimationChoice } from './useAnimationChoice';
import type { PhotoEntry } from './formTypes';
import { PortraitTips, SourceTile, UploadTile } from './PortraitSourceTiles';

interface LivingPortraitStepProps {
  portrait: PhotoEntry | null;
  photos: PhotoEntry[];
  /** Photo added only for the portrait, if any. */
  upload: PhotoEntry | null;
  choice: AnimationChoice;
  onChoose: (choice: AnimationChoice) => void;
  onUpload: (file: File) => void;
  /** The photo the choice points at. */
  target: PhotoEntry | null;
  consent: boolean;
  onConsent: (value: boolean) => void;
  showConsent: boolean;
  /** Production has started: the photo can no longer be changed here. */
  locked: boolean;
}

/** Premium step: the photo our team brings to life. It does not have to be the main photo. */
export const LivingPortraitStep = ({
  portrait, photos, upload, choice, onChoose, onUpload, target, consent, onConsent, showConsent, locked,
}: LivingPortraitStepProps) => {
  if (locked) {
    return (
      <div className={`${CARD} md:p-8 flex flex-col sm:flex-row gap-6 sm:items-start`}>
        {target && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={target.preview} alt="Photo used for the living portrait" className="w-32 aspect-[4/5] rounded-[14px] object-cover bg-soft shrink-0" />
        )}
        <div className="flex flex-col gap-2">
          <h2 className="type-card-heading text-ink">Photo for the living portrait</h2>
          <p className="type-body text-muted">
            Our team has already started on the living portrait, so this photo stays as it is. To use a different
            one, please get in touch with us.
          </p>
        </div>
      </div>
    );
  }

  const isChecked = (c: AnimationChoice) =>
    c.kind === choice.kind && (c.kind !== 'gallery' || (choice.kind === 'gallery' && choice.key === c.key));

  return (
    <div className={`${CARD} md:p-8 flex flex-col gap-6`}>
      <div className="flex flex-col gap-2">
        <h2 className="type-card-heading text-ink">Photo for the living portrait</h2>
        <p className="type-body text-muted">
          Choose the photo our team will bring to life. It can be the main photo, one from the gallery, or a
          different one.
        </p>
      </div>

      <PortraitTips />

      <fieldset className="min-w-0">
        <legend className="sr-only">Photo for the living portrait</legend>
        <div className="grid grid-cols-3 sm:grid-cols-4 gap-3">
          {portrait && (
            <SourceTile
              id="source-main" label="Main photo" src={portrait.preview}
              checked={isChecked({ kind: 'main' })} onSelect={() => onChoose({ kind: 'main' })}
            />
          )}
          {photos.map((p, i) => {
            const c: AnimationChoice = { kind: 'gallery', key: entryKey(p) };
            return (
              <SourceTile
                key={c.key} id={`source-photo-${i}`} label={`Photo ${i + 1}`} src={p.preview}
                checked={isChecked(c)} onSelect={() => onChoose(c)}
              />
            );
          })}
          {upload && (
            <SourceTile
              id="source-upload" label="Added for the portrait" src={upload.preview}
              checked={isChecked({ kind: 'upload' })} onSelect={() => onChoose({ kind: 'upload' })}
            />
          )}
          <UploadTile onUpload={onUpload} />
        </div>
        {!target && (
          <p className="type-caption text-muted mt-4">
            {portrait || photos.length || upload
              ? 'Choose one of the photos above.'
              : 'Add a photo here, or go back and add a main photo.'}
          </p>
        )}
      </fieldset>

      {showConsent && (
        <label htmlFor="portrait-consent" className="flex items-start gap-3 rounded-[16px] bg-sand px-5 py-4 type-caption text-ink cursor-pointer">
          <input
            id="portrait-consent" type="checkbox" checked={consent}
            onChange={(e) => onConsent(e.target.checked)}
            className="mt-1 h-4 w-4 shrink-0 accent-ink"
          />
          <span>{AI_CONSENT_TEXT}</span>
        </label>
      )}
    </div>
  );
};
