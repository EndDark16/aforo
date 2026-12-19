"use client";

import { useRouter } from "next/navigation";

import { UpcomingClasses } from "@/components/staff/upcoming-classes";
import { PageHeader } from "@/components/states";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { WeekCalendar } from "@/components/week-calendar";

/** Today and tomorrow first; the whole week waits in its own tab instead of repeating below (audit I4). */
export default function StaffClassesPage() {
  const router = useRouter();
  return (
    <>
      <PageHeader
        title="Clases"
        description="Abre una clase para ver la lista, tomar asistencia o cancelarla."
      />
      <Tabs defaultValue="upcoming">
        <TabsList>
          <TabsTrigger value="upcoming">Hoy y mañana</TabsTrigger>
          <TabsTrigger value="week">Semana</TabsTrigger>
        </TabsList>
        <TabsContent value="upcoming" className="mt-2">
          <UpcomingClasses />
        </TabsContent>
        <TabsContent value="week" className="mt-2">
          <WeekCalendar
            staff
            onSelect={(s) => router.push(`/estudio/clases/${s.id}`)}
          />
        </TabsContent>
      </Tabs>
    </>
  );
}
