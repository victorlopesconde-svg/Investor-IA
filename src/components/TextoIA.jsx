import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import './TextoIA.css';

/**
 * Texto escrito pela IA. Imagens não são carregadas: uma página maliciosa lida pela IA poderia usar o
 * endereço de uma imagem para levar dados da conversa para fora. Links abrem em outra aba.
 */
const COMPONENTES = {
  img: ({ alt }) => (alt ? <em>[imagem: {alt}]</em> : null),
  a: ({ href, children }) => <a href={href} target="_blank" rel="noopener noreferrer nofollow">{children}</a>,
  table: ({ children }) => <div className="ui-tabela-caixa"><table>{children}</table></div>,
};

export default function TextoIA({ children }) {
  return (
    <div className="texto-ia">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={COMPONENTES}>{children}</ReactMarkdown>
    </div>
  );
}
