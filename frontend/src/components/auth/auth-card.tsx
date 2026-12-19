import type { ReactNode } from "react";

import { Brand } from "@/components/brand";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
} from "@/components/ui/card";
import { DocumentTitle } from "@/hooks/use-document-title";

export function AuthCard({
  title,
  description,
  children,
  footer,
}: {
  title: string;
  description?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-6 bg-secondary/40 px-4 py-10">
      <DocumentTitle title={title} />
      <Brand />
      <Card className="w-full max-w-md">
        <CardHeader>
          {/* The card title is the page's only heading. */}
          <h1
            data-slot="card-title"
            className="font-heading text-xl leading-snug font-medium"
          >
            {title}
          </h1>
          {description ? (
            <CardDescription>{description}</CardDescription>
          ) : null}
        </CardHeader>
        <CardContent>{children}</CardContent>
      </Card>
      {footer ? (
        <div className="text-center text-sm text-muted-foreground">
          {footer}
        </div>
      ) : null}
    </main>
  );
}
