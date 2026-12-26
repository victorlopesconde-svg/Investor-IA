/**
 * Leitor de Server-Sent Events. O EventSource do navegador não envia cabeçalhos, e o token teria de ir
 * na URL, onde fica gravado em logs. Com fetch, ele vai no cabeçalho Authorization.
 *
 * Recebe pedaços de texto em qualquer corte e chama `aoEvento(nome, dados)` a cada evento completo.
 */
export function criarLeitorSSE(aoEvento) {
  let resto = '';
  return (pedaco) => {
    resto = (resto + pedaco).replace(/\r\n/g, '\n');
    let fim;
    while ((fim = resto.indexOf('\n\n')) >= 0) {
      const bloco = resto.slice(0, fim);
      resto = resto.slice(fim + 2);
      let nome = 'message';
      const dados = [];
      for (const linha of bloco.split('\n')) {
        if (linha.startsWith('event:')) nome = linha.slice(6).trim();
        else if (linha.startsWith('data:')) dados.push(linha.slice(5).trimStart());
      }
      if (dados.length) aoEvento(nome, dados.join('\n'));
    }
  };
}
