'use client';

import { useRef, useState } from 'react';
import { livingPortrait } from '@/app/lib/api';
import type { AnimationSource, MemorialPageListItem, PortraitStatus } from '@/app/lib/types';
import { PORTRAIT_STATUS_LABEL } from './portraitStatus';
import { BTN_SM_DANGER, BTN_SM_SOFT, ERROR_TEXT, HINT, LINK } from '@/components/ui/styles';

/** Match MAX_LIVING_PORTRAIT_BYTES / MAX_LIVING_PORTRAIT_GIF_BYTES on the backend. */
const MAX_VIDEO_BYTES = 100 * 1024 * 1024;
const MAX_GIF_BYTES = 30 * 1024 * 1024;

const isGif = (file: File) => /\.gif$/i.test(file.name) || file.type === 'image/gif';
const isVideo = (file: File) => /\.(mp4|webm)$/i.test(file.name) || /^video\/(mp4|webm)$/.test(file.type);

const SOURCE_LABEL: Record<AnimationSource['media_type'], string> = {
  portrait: 'the main photo',
  photo: 'a gallery photo',
  animation_source: 'uploaded for the portrait',
};

/** The photo the family chose to animate, with a link to the full-size file. */
const SourcePhoto = ({ source }: { source: AnimationSource | null | undefined }) =>
  source ? (
    <div className="flex items-center gap-3">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={source.file_url} alt="" className="w-12 aspect-[4/5] rounded-[8px] object-cover bg-soft shrink-0" />
      <p className="type-caption text-ink">
        Photo to animate: {SOURCE_LABEL[source.media_type]}.{' '}
        <a href={source.file_url} target="_blank" rel="noopener noreferrer" className={`font-medium ${LINK}`}>
          Open full size
        </a>
      </p>
    </div>
  ) : (
    <p className={HINT}>No photo to animate yet — the family has not added one.</p>
  );

type SettableStatus = Exclude<PortraitStatus, 'none' | 'done'>;
const SETTABLE: { status: SettableStatus; label: string }[] = [
  { status: 'pending', label: 'Set pending' },
  { status: 'processing', label: 'Set processing' },
  { status: 'failed', label: 'Set failed' },
];

interface PortraitToolsProps {
  page: MemorialPageListItem;
  onChanged: () => void;
}

export const PortraitTools = ({ page, onChanged }: PortraitToolsProps) => {
  const fileRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const status = page.portrait_animation_status ?? 'none';

  const finish = (ok: boolean, err: string, msg: string) => {
    setBusy('');
    if (ok) { setMessage(msg); onChanged(); } else setError(err);
  };

  const onFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    setError(''); setMessage('');
    const gif = isGif(file);
    if (!gif && !isVideo(file)) { setError('Please choose an MP4 or WebM video, or an animated GIF.'); return; }
    if (gif && file.size > MAX_GIF_BYTES) { setError('The GIF must be 30 MB or smaller.'); return; }
    if (!gif && file.size > MAX_VIDEO_BYTES) { setError('The video must be 100 MB or smaller.'); return; }
    setBusy(gif ? 'convert' : 'upload');
    const fd = new FormData();
    fd.append('file', file);
    const res = await livingPortrait.upload(page.slug, fd);
    finish(res.success, res.success ? '' : res.error, 'Living Portrait uploaded.');
  };

  const setStatus = async (s: SettableStatus) => {
    setBusy(s); setError(''); setMessage('');
    const res = await livingPortrait.setStatus(page.slug, s);
    finish(res.success, res.success ? '' : res.error, 'Status updated.');
  };

  const remove = async () => {
    setBusy('remove'); setError(''); setMessage('');
    const res = await livingPortrait.remove(page.slug);
    finish(res.success, res.success ? '' : res.error, 'Video removed.');
  };

  const fileId = `portrait-file-${page.id}`;
  return (
    <div className="flex flex-col gap-2">
      <p className="type-caption text-ink">Living Portrait: <span className="font-medium">{PORTRAIT_STATUS_LABEL[status]}</span></p>
      <SourcePhoto source={page.animation_source} />
      <label htmlFor={fileId} className={HINT}>
        Upload the finished portrait: MP4 or WebM up to 100 MB, or an animated GIF up to 30 MB (converted to MP4)
      </label>
      <input
        ref={fileRef} id={fileId} type="file" accept="video/mp4,video/webm,image/gif,.mp4,.webm,.gif"
        disabled={busy !== ''} onChange={(e) => void onFile(e)}
        className="type-caption text-ink max-w-full file:mr-3 file:h-8 file:rounded-full file:border-0 file:bg-ink/[0.07] file:px-3.5 file:font-display file:font-medium file:text-[13px] file:text-ink file:cursor-pointer disabled:opacity-50"
      />
      <div className="flex flex-wrap gap-2">
        {SETTABLE.filter((s) => s.status !== status).map((s) => (
          <button key={s.status} type="button" disabled={busy !== ''} onClick={() => void setStatus(s.status)} className={BTN_SM_SOFT}>
            {busy === s.status ? 'Saving…' : s.label}
          </button>
        ))}
        {status === 'done' && (
          <button type="button" disabled={busy !== ''} onClick={() => void remove()} className={BTN_SM_DANGER}>
            {busy === 'remove' ? 'Removing…' : 'Remove video'}
          </button>
        )}
      </div>
      <p role="status" className={`${HINT} empty:hidden`}>
        {busy === 'upload' ? 'Uploading video…' : busy === 'convert' ? 'Uploading and converting the GIF…' : message}
      </p>
      <p role="alert" className={`${ERROR_TEXT} empty:hidden`}>{error}</p>
    </div>
  );
};
