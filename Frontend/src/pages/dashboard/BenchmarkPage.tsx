import { Card, CardTitle } from '@/components/ui/Card';

const MISSING_STEPS = [
  'Repeat the evaluation with copies of the same original image kept in one data split.',
  'Test the models on a dataset that was not used for training.',
  'Report the results for each class, with the test set and the method.',
];

export default function BenchmarkPage() {
  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-text-primary sm:text-2xl">
          Model Evaluation
        </h1>
        <p className="mt-1 text-sm text-text-muted">
          No accuracy figure is given for OncoVision AI yet.
        </p>
      </div>

      <Card className="space-y-3 p-5">
        <CardTitle className="text-sm font-semibold">What is still missing</CardTitle>
        <ul className="list-disc space-y-2 pl-5 text-sm leading-relaxed text-text-secondary">
          {MISSING_STEPS.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ul>
      </Card>

      <p className="text-sm leading-relaxed text-text-muted">
        OncoVision AI is a research prototype and is not clinically validated. The confidence shown with a
        prediction is a score from the models, not a measure of how often they are right.
      </p>
    </div>
  );
}
