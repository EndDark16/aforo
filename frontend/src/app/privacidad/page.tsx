import type { Metadata } from "next";
import Link from "next/link";

import { Brand } from "@/components/brand";

export const metadata: Metadata = { title: "Política de privacidad" };

export default function PrivacyPage() {
  return (
    <main className="mx-auto max-w-3xl px-4 py-10">
      <Brand />
      <article className="mt-8 space-y-5 text-sm leading-relaxed [&_h2]:mt-8 [&_h2]:text-lg [&_h2]:font-semibold [&_h2]:text-foreground">
        <h1 className="text-3xl font-semibold tracking-tight">
          Política de tratamiento de datos personales
        </h1>
        <p className="text-muted-foreground">
          Última actualización: diciembre de 2026.
        </p>
        <p>
          Esta política explica cómo Aforo y cada estudio que usa Aforo tratan
          tus datos personales, en cumplimiento de la Ley Estatutaria 1581 de
          2012 y el Decreto 1377 de 2013 de Colombia.
        </p>
        <h2>Responsable y encargado</h2>
        <p>
          El estudio en el que te registras es el responsable del tratamiento de
          tus datos. Aforo actúa como encargado: almacena y procesa los datos
          por cuenta del estudio para prestar el servicio de reservas.
        </p>
        <h2>Datos que tratamos</h2>
        <ul className="list-disc space-y-1 pl-5">
          <li>Nombre, correo electrónico y, si lo das, número de celular.</li>
          <li>
            Reservas, asistencia, inasistencias, compras de paquetes y
            movimientos de créditos.
          </li>
          <li>
            Datos técnicos de seguridad: dirección IP para limitar intentos de
            ingreso y registros de auditoría.
          </li>
        </ul>
        <p>
          No tratamos datos sensibles ni datos de pago: los pagos se hacen
          directamente en el estudio.
        </p>
        <h2>Finalidades</h2>
        <ul className="list-disc space-y-1 pl-5">
          <li>
            Gestionar tu cuenta, tus reservas, la lista de espera y tus
            créditos.
          </li>
          <li>
            Enviarte avisos de servicio: confirmaciones, cancelaciones, ofertas
            de cupo y vencimientos.
          </li>
          <li>
            Generar reportes agregados de ocupación e ingresos para el estudio.
          </li>
          <li>Proteger el servicio contra accesos no autorizados.</li>
        </ul>
        <h2>Tus derechos</h2>
        <p>
          Puedes conocer, actualizar, rectificar y suprimir tus datos, revocar
          esta autorización y solicitar prueba de ella, en los términos del
          artículo 8 de la Ley 1581 de 2012. Escribe al estudio en el que te
          registraste; el estudio responderá consultas en máximo 10 días hábiles
          y reclamos en máximo 15 días hábiles.
        </p>
        <h2>Seguridad y conservación</h2>
        <p>
          Las contraseñas se guardan cifradas con Argon2, la comunicación viaja
          cifrada (HTTPS) y los datos de cada estudio están aislados entre sí.
          Conservamos los datos mientras tengas una cuenta activa en el estudio
          y durante el tiempo que exijan las obligaciones contables y legales.
        </p>
        <h2>Transferencia internacional</h2>
        <p>
          Los servidores del servicio pueden estar fuera de Colombia, en
          proveedores de infraestructura que ofrecen niveles adecuados de
          protección de datos.
        </p>
        <h2>Demo pública</h2>
        <p>
          La demo “Pulso Studio” usa solo datos ficticios y se borra todos los
          días.
        </p>
        <p className="pt-6">
          <Link href="/" className="font-medium text-primary hover:underline">
            Volver al inicio
          </Link>
        </p>
      </article>
    </main>
  );
}
