import { createContext, useContext, useEffect, useState } from 'react';

const CHAVE = 'investoria-theme';
const ThemeContext = createContext({ theme: 'dark', toggleTheme: () => {}, setTheme: () => {} });

/** Chamada em main.jsx antes do primeiro desenho, para a tela não piscar no tema errado. */
// eslint-disable-next-line react-refresh/only-export-components
export function temaSalvo() {
  try {
    return localStorage.getItem(CHAVE) === 'light' ? 'light' : 'dark';
  } catch {
    return 'dark'; // navegador com armazenamento bloqueado
  }
}

export function ThemeProvider({ children }) {
  const [theme, setTheme] = useState(temaSalvo);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    try { localStorage.setItem(CHAVE, theme); } catch { /* armazenamento bloqueado: vale só nesta visita */ }
  }, [theme]);

  const toggleTheme = () => setTheme((t) => (t === 'dark' ? 'light' : 'dark'));

  return <ThemeContext.Provider value={{ theme, toggleTheme, setTheme }}>{children}</ThemeContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export const useTheme = () => useContext(ThemeContext);
