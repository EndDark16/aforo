import { AppShell } from "@/components/app-shell";
import { RequireRole } from "@/components/require-role";

/** Every role gets the demo inbox: it shows the emails the outbox sent to the current user. */
export default function InboxLayout({ children }: LayoutProps<"/bandeja">) {
  return (
    <RequireRole roles={["client", "coach", "owner"]}>
      <AppShell>{children}</AppShell>
    </RequireRole>
  );
}
