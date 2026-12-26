import { CloseIcon } from '@/components/ui/icons';
import { FIELD, FOCUS } from '@/components/ui/styles';
import { MAX_CAPTION_LENGTH, type PhotoEntry } from './formTypes';

interface PhotoCardProps {
  photo: PhotoEntry;
  /** 1-based position, used to name the controls. */
  position: number;
  onCaption: (caption: string) => void;
  onRemove: () => void;
}

/** One gallery photo in the form: the picture, a remove button and its caption. */
export const PhotoCard = ({ photo, position, onCaption, onRemove }: PhotoCardProps) => (
  <div className="flex flex-col gap-2 min-w-0">
    <div className="relative rounded-[12px] overflow-hidden aspect-square bg-soft">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={photo.preview} alt="" className="w-full h-full object-cover" />
      <button
        type="button"
        aria-label={`Remove photo ${position}`}
        onClick={onRemove}
        className={`absolute top-1.5 right-1.5 w-11 h-11 rounded-full bg-white/90 text-danger flex items-center justify-center shadow-control transition-opacity hover:opacity-85 ${FOCUS}`}
      >
        <CloseIcon className="w-4 h-4" />
      </button>
    </div>
    <textarea
      rows={2}
      value={photo.caption ?? ''}
      maxLength={MAX_CAPTION_LENGTH}
      aria-label={`Caption for photo ${position}`}
      placeholder="Add a caption"
      // A caption is one line of text; pasted line breaks become spaces.
      onChange={(e) => onCaption(e.target.value.replace(/\s*\n\s*/g, ' '))}
      className={`${FIELD} resize-none`}
    />
  </div>
);
