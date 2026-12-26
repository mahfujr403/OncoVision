import { MAX_IMAGE_SIZE_MB } from '@/constants/app';
import type { WorkflowStep } from './types';

export const WORKFLOW_STEPS: WorkflowStep[] = [
  {
    step: 1,
    label: 'Upload Image',
    description: 'Select one histopathology image in JPEG, PNG or TIFF format.',
    icon: 'upload',
  },
  {
    step: 2,
    label: 'AI Processing',
    description: 'Up to three models classify the image, one after another.',
    icon: 'cpu',
  },
  {
    step: 3,
    label: 'Ensemble Decision',
    description: 'Weighted voting gives the final class and its confidence.',
    icon: 'git-merge',
  },
  {
    step: 4,
    label: 'Generate Report',
    description: 'You can download a report of the result.',
    icon: 'file-text',
  },
];

export const SUPPORTED_FORMATS = [
  { ext: 'JPG', mime: 'image/jpeg', description: 'JPEG images' },
  { ext: 'JPEG', mime: 'image/jpeg', description: 'JPEG images' },
  { ext: 'PNG', mime: 'image/png', description: 'Portable Network Graphics' },
  { ext: 'TIFF', mime: 'image/tiff', description: 'Tagged Image File Format' },
] as const;

export const IMAGE_REQUIREMENTS = [
  { label: 'Smallest image', value: '32 × 32 px' },
  { label: 'Largest image', value: '4096 × 4096 px' },
  { label: 'Maximum file size', value: `${MAX_IMAGE_SIZE_MB} MB` },
  { label: 'Color mode', value: 'RGB (H&E stained)' },
] as const;
