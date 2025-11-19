import { useEffect, useState } from "react";

export function useLiveInvoice(nmi, pollMs = 5000) {
  const [invoice, setInvoice] = useState(null);
  useEffect(() => {
    let mounted = true;
    async function fetchInvoice() {
      const res = await fetch(`/invoice?nmi=${encodeURIComponent(nmi)}`);
      if (!mounted) return;
      if (res.ok) {
        const body = await res.json();
        setInvoice(body);
      }
    }
    fetchInvoice();
    const t = setInterval(fetchInvoice, pollMs);
    return () => {
      mounted = false;
      clearInterval(t);
    };
  }, [nmi, pollMs]);
  return invoice;
}
