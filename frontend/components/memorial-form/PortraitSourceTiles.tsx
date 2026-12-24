'use client';

import { useRef, useState } from 'react';
import { CheckIcon, CloseIcon, PlusIcon, TickIcon } from '@/components/ui/icons';
import { ERROR_TEXT, FOCUS } from '@/components/ui/styles';
import { IMAGE_ACCEPT, screenImages } from './imageFiles';

interface SourceTileProps {
  id: string;
  label: string;
  src: string;
  checked: boolean;
  onSelect: () => void;
}

/** One photo in the Living portrait radio group; the chosen one gets an ink ring and a tick. */
export const SourceTile = ({ id, label, src, checked, onSelect }: SourceTileProps) => (
  <div className="relative min-w-0">
    <input id={id} type="radio" name="portrait-source" checked={checked} onChange={onSelect} className="peer sr-only" />
    <label
      htmlFor={id}
      className="flex flex-col gap-2 cursor-pointer rounded-[16px] peer-focus-visible:outline-2 peer-focus-visible:outline-offset-4 peer-focus-visible:outline-bronze-deep"
    >
      <span
        className={`relative block aspect-[4/5] rounded-[14px] overflow-hidden bg-soft transition-shadow duration-300 ${
          checked ? 'ring-2 ring-ink ring-offset-2 ring-offset-white' : 'ring-1 ring-ink/10 hover:ring-ink/30'
        }`}
      >
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={src} alt="" className="w-full h-full object-cover" />
        {checked && (
          <span aria-hidden="true" className="absolute top-2 right-2 w-6 h-6 rounded-full bg-ink text-white flex items-center justify-center">
            <TickIcon className="w-3.5 h-3.5" />
          </span>
        )}
      </span>
      <span className={`type-utility text-center truncate ${checked ? 'text-ink font-medium' : 'text-muted'}`}>{label}</span>
    </label>
  </div>
);

/** Dashed tile that picks a photo just for the portrait (it stays out of the gallery). */
export const UploadTile = ({ onUpload }: { onUpload: (file: File) => void }) => {
  const inputRef = useRef<HTMLInputElement>(null);
  const [error, setError] = useState('');
  return (
    <div className="flex flex-col gap-2 min-w-0">
      <button
        type="button"
        onClick={() => inputRef.current?.click()}
        className={`aspect-[4/5] rounded-[14px] border-2 border-dashed border-ink/20 bg-canvas hover:border-ink/35 hover:bg-soft transition-colors duration-300 flex flex-col items-center justify-center gap-2 px-2 ${FOCUS}`}
      >
        <span className="w-10 h-10 rounded-full bg-white flex items-center justify-center text-bronze">
          <PlusIcon className="w-5 h-5" />
        </span>
        <span className="type-utility font-medium text-ink text-center">Add a different photo</span>
      </button>
      {error && <p role="alert" className={`${ERROR_TEXT} text-center`}>{error}</p>}
      <input
        ref={inputRef} type="file" accept={IMAGE_ACCEPT} className="hidden"
        onChange={(e) => {
          const { accepted, rejected } = screenImages(e.target.files ? [e.target.files[0]] : []);
          setError(rejected[0] ?? '');
          if (accepted[0]) onUpload(accepted[0]);
          e.target.value = '';
        }}
      />
    </div>
  );
};

const WORKS = [
  'The face turned towards the camera',
  'One person, nothing covering the face',
  'Sharp and evenly lit — a scan of an old print is fine',
];
const AVOID = [
  'Group photos or faces in profile',
  'Sunglasses, hats or hands over the face',
  'Small, blurry or heavily filtered pictures',
];

/** What makes a photo animate well, in two short lists. */
export const PortraitTips = () => (
  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 rounded-[16px] bg-soft p-5">
    <div className="flex flex-col gap-2.5">
      <h3 className="type-caption font-medium text-ink">Works best</h3>
      <ul className="flex flex-col gap-2 list-none">
        {WORKS.map((t) => (
          <li key={t} className="flex gap-2.5 type-caption text-ink">
            <CheckIcon className="w-5 h-5 shrink-0 text-bronze" /> {t}
          </li>
        ))}
      </ul>
    </div>
    <div className="flex flex-col gap-2.5">
      <h3 className="type-caption font-medium text-ink">Avoid</h3>
      <ul className="flex flex-col gap-2 list-none">
        {AVOID.map((t) => (
          <li key={t} className="flex gap-2.5 type-caption text-muted">
            <CloseIcon className="w-5 h-5 shrink-0 text-muted" /> {t}
          </li>
        ))}
      </ul>
    </div>
  </div>
);
