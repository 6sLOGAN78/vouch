import Link from "next/link";
import { Plug } from "lucide-react";
import { Empty } from "@/components/ui/Empty";

export default function AppsPlaceholderPage() {
  return (
    <div className="mx-auto max-w-[1200px] px-4 sm:px-6 py-10">
      <Empty
        icon={<Plug className="h-5 w-5" aria-hidden="true" />}
        title="Connected apps"
        description="Sandbox app management is delivered in the next web track. Pending app permission requests appear directly on each job screen."
        action={
          <Link
            href="/jobs/"
            className="vouch-pressable inline-flex min-h-11 items-center rounded-[10px] border border-metal bg-metal px-4 text-[0.9375rem] font-medium text-on-fill hover:bg-metal-hover"
          >
            Open your jobs
          </Link>
        }
      />
    </div>
  );
}
