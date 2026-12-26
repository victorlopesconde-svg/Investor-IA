import { useEffect, useState } from 'react';

const carregados = new Map();

/** Carrega um script externo uma vez só e avisa quando ficou pronto. Só o login usa (Google e Cloudflare). */
export function useScript(src) {
  const [pronto, setPronto] = useState(false);
  useEffect(() => {
    if (!src) return undefined;
    if (!carregados.has(src)) {
      carregados.set(src, new Promise((ok, falha) => {
        const tag = document.createElement('script');
        tag.src = src;
        tag.async = true;
        tag.onload = ok;
        tag.onerror = () => { carregados.delete(src); falha(new Error('script bloqueado')); };
        document.head.appendChild(tag);
      }));
    }
    let ativo = true;
    carregados.get(src).then(() => ativo && setPronto(true), () => {});
    return () => { ativo = false; };
  }, [src]);
  return pronto;
}
