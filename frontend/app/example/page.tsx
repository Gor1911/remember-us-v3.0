import { ExampleMemorialPage } from '@/components/example/ExampleMemorialPage';
import { EXAMPLE_VIEW } from '@/components/example/exampleView';

export default function ExamplePage() {
  return <ExampleMemorialPage view={EXAMPLE_VIEW} other={{ href: '/example/civilian', label: 'See a civilian memorial' }} />;
}
