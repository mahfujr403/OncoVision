import { Users } from "lucide-react"
import { cn } from "@/lib/utils"

interface DemoWorkspaceBannerProps {
  className?: string
}

/**
 * Shown above every admin page to a visitor who uses the shared demo admin.
 * The limit itself is enforced by the backend; this only explains it.
 */
export function DemoWorkspaceBanner({ className }: DemoWorkspaceBannerProps) {
  return (
    <div
      role="status"
      className={cn(
        "flex items-start gap-3 rounded-lg border border-primary/20 bg-primary/5 px-4 py-3",
        className,
      )}
    >
      <Users className="mt-0.5 h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
      <div className="space-y-0.5">
        <p className="text-sm font-semibold text-text-primary">
          Demo workspace: sample accounts only
        </p>
        <p className="text-xs text-text-secondary leading-relaxed">
          You are using the shared demo admin. It shows and changes demo and sample accounts only.
          Real accounts are hidden.
        </p>
      </div>
    </div>
  )
}
