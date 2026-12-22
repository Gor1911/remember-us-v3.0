import type { GalleryPhoto } from '@/components/memorial/GalleryLightbox';
import { COVER_CIVILIAN, type MemorialView } from '@/components/memorial/profile/types';

/**
 * The civilian example memorial. A fictional person: the name, story and places are sample content.
 * One woman throughout — the avatar, the living portrait and the first photo are the same picture
 * (public/images/CREDITS.md). The other photos are credited stock without identifiable people.
 */
const CIVILIAN = {
  name: 'Margaret Ellen Hayes',
  years: '1941 – 2024',
  descriptor: 'Teacher · Mother · Grandmother',
  paragraphs: [
    'Margaret Ellen Hayes was born on April 17, 1941, in Asheville, North Carolina, the eldest of three daughters. Her mother taught piano in the front room, and Margaret grew up with music in the house and a book always open on the kitchen table.',
    'She trained as a teacher and, in 1964, took her first classroom in Portland, Oregon. For thirty-six years she taught second grade at a small school on the east side of the city, where generations of children learned to read at the low table by her window.',
    'In 1966 she married Thomas Hayes, a carpenter who built the garden beds she tended for the rest of her life. Together they raised two children, Anne and Michael, and later welcomed five grandchildren, who remember her lemon cake, her patience, and the handwritten letters she kept sending long after everyone else had stopped.',
    'Margaret retired in 2000 and spent her afternoons in the garden and her evenings reading aloud at the neighborhood library. She passed away peacefully at home on September 2, 2024, at the age of 83, with her family beside her.',
  ],
  timeline: [
    { year: '1941', label: 'Born',            desc: 'Asheville, North Carolina' },
    { year: '1964', label: 'First classroom', desc: 'Second grade, Portland, Oregon' },
    { year: '1966', label: 'Married Thomas',  desc: 'A carpenter, and her garden builder' },
    { year: '1969', label: 'Anne is born',    desc: 'Michael follows in 1972' },
    { year: '2000', label: 'Retired',         desc: 'After 36 years of teaching' },
    { year: '2024', label: 'Passed away',     desc: 'Aged 83, at home' },
  ],
  gallery: [
    { id: '1', src: '/images/example-civilian.jpg', alt: 'Margaret smiling at home, in a pink cardigan and silver earrings', caption: 'At home in Portland, spring 2019', featured: true },
    { id: '2', src: '/images/stock/memory-photos.jpg', alt: 'Hands holding a stack of old black-and-white family photographs', caption: 'The shoebox of class photos she kept' },
    { id: '3', src: '/images/stock/memory-dandelions.jpg', alt: 'Dandelion clocks in tall grass at sunset', caption: 'The meadow behind the garden' },
  ] as GalleryPhoto[],
};

/** The civilian example memorial, in the same presentation model as a real memorial. */
export const CIVILIAN_EXAMPLE_VIEW: MemorialView = {
  type: 'civilian',
  name: CIVILIAN.name,
  years: CIVILIAN.years,
  descriptor: CIVILIAN.descriptor,
  cover: COVER_CIVILIAN,
  portrait: { src: '/images/example-civilian-avatar.jpg', unoptimized: false, position: 'object-center' },
  living: {
    src: '/images/civilian-portrait.mp4',
    poster: '/images/civilian-portrait-poster.jpg',
    unoptimized: false,
  },
  story: CIVILIAN.paragraphs,
  timeline: CIVILIAN.timeline.map((e) => ({ key: e.year + e.label, year: e.year, title: e.label, description: e.desc })),
  photos: CIVILIAN.gallery,
  facts: [
    { label: 'Born', value: 'April 17, 1941 · Asheville, North Carolina' },
    { label: 'Passed away', value: 'September 2, 2024 · Portland, Oregon' },
    { label: 'Age', value: '83 years' },
    { label: 'Occupation', value: 'Elementary school teacher' },
    { label: 'Family', value: 'Wife of Thomas · mother of two · grandmother of five' },
  ],
  awards: [],
  qr: { src: '/images/qr-example-civilian.svg', unoptimized: true },
};
