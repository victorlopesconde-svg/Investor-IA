import { Component } from 'react';
import { Botao } from './ui';

/**
 * Sem isto, um erro em qualquer tela deixa o site inteiro em branco.
 * Depois de uma atualização do site, os arquivos antigos deixam de existir: nesse caso, recarrega
 * sozinho uma única vez.
 */
export default class LimiteDeErro extends Component {
  state = { erro: null };

  static getDerivedStateFromError(erro) {
    return { erro };
  }

  componentDidCatch(erro) {
    if (!/dynamically imported module|Importing a module|error loading/i.test(erro?.message || '')) return;
    try {
      if (Date.now() - Number(sessionStorage.getItem('investoria-recarregou') || 0) < 60_000) return;
      sessionStorage.setItem('investoria-recarregou', String(Date.now()));
      window.location.reload();
    } catch {
      // Armazenamento bloqueado: a pessoa usa o botão.
    }
  }

  render() {
    if (!this.state.erro) return this.props.children;
    return (
      <div className="ui-vazio" role="alert">
        <h2>Algo deu errado nesta tela</h2>
        <p>Seus dados estão salvos. Recarregue a página para continuar.</p>
        <div className="ui-vazio-acoes"><Botao onClick={() => window.location.reload()}>Recarregar</Botao></div>
      </div>
    );
  }
}
