import { PLACEHOLDER_BODY, type LegalBlock, type LegalSection } from '@/components/legal/legalTypes';

interface LegalSectionBodyProps {
  section: LegalSection;
}

const Block = ({ block }: { block: LegalBlock }) => {
  switch (block.kind) {
    case 'h3':
      return <h3 className="mt-3 type-body font-medium text-ink">{block.text}</h3>;
    case 'p':
      return <p className="type-body text-muted">{block.text}</p>;
    case 'ul':
    case 'ol': {
      const List = block.kind;
      return (
        <List
          className={`flex flex-col gap-1.5 pl-5 type-body text-muted marker:text-bronze ${
            block.kind === 'ul' ? 'list-disc' : 'list-decimal'
          }`}
        >
          {block.items.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </List>
      );
    }
  }
};

/** A section's final text, or its summary and the counsel placeholder while the text is pending. */
export const LegalSectionBody = ({ section }: LegalSectionBodyProps) => {
  if (!section.body) {
    return (
      <div className="mt-3 flex flex-col gap-3">
        {section.summary && <p className="type-body text-muted">{section.summary}</p>}
        <p className="type-body text-muted italic">{PLACEHOLDER_BODY}</p>
      </div>
    );
  }
  return (
    <div className="mt-3 flex flex-col gap-3">
      {section.body.map((block, i) => (
        <Block key={i} block={block} />
      ))}
    </div>
  );
};
