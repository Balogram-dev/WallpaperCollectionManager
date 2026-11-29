export default function ComingSoon({ label, phase }: { label: string; phase: number }) {
  return (
    <div className="flex h-full flex-col items-center justify-center p-10 text-center">
      <div className="rounded-2xl border border-dashed border-neutral-300 px-10 py-8 dark:border-[#26262e]">
        <div className="text-sm font-medium">{label}</div>
        <p className="mt-1 max-w-sm text-xs text-neutral-500 dark:text-neutral-400">
          This module is planned for Phase {phase} of the implementation roadmap. Nothing has
          been built here yet — the phase order is fixed so the processing engine lands before
          the interfaces that use it.
        </p>
      </div>
    </div>
  );
}
