"use client";

import { useState } from "react";

/**
 * Where focus goes when a dialog closes (audit P7): back to whatever opened it, also when the
 * dialog was opened from state rather than from its own trigger, and to the page heading when that
 * element is gone (a cancelled booking's row, for instance) instead of falling to the top of the page.
 */
export function useReturnFocus(
  onCloseAutoFocus?: (event: Event) => void,
): (event: Event) => void {
  // Read while the dialog first renders, before its focus trap moves focus inside.
  const [opener] = useState<Element | null>(() =>
    typeof document === "undefined" ? null : document.activeElement,
  );
  return (event: Event) => {
    onCloseAutoFocus?.(event);
    if (event.defaultPrevented) return;
    const target =
      opener instanceof HTMLElement &&
      opener.isConnected &&
      opener !== document.body
        ? opener
        : document.querySelector<HTMLElement>("main h1");
    if (!target) return;
    event.preventDefault();
    if (target.tagName === "H1" && !target.hasAttribute("tabindex"))
      target.setAttribute("tabindex", "-1");
    target.focus({ preventScroll: target.tagName === "H1" ? false : true });
  };
}
