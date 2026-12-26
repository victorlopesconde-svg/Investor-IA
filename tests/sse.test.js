import assert from 'node:assert/strict';
import { test } from 'node:test';
import { criarLeitorSSE } from '../src/lib/sse.js';

test('junta eventos cortados em qualquer ponto e ignora pings e comentários', () => {
  const texto = 'event: connected\r\ndata: {"status":"ok"}\r\n\r\n: comentário\n\nevent: ping\ndata: {}\n\nevent: alert\ndata: {"title":"PETR4 caiu 5%"}\n\n';
  for (let tamanho = 1; tamanho < 12; tamanho++) {
    const recebidos = [];
    const ler = criarLeitorSSE((nome, dados) => recebidos.push([nome, dados]));
    for (let i = 0; i < texto.length; i += tamanho) ler(texto.slice(i, i + tamanho));
    assert.deepEqual(recebidos.map(([n]) => n), ['connected', 'ping', 'alert'], `cortes de ${tamanho}`);
    assert.equal(JSON.parse(recebidos[2][1]).title, 'PETR4 caiu 5%');
  }
});
