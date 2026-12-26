import assert from 'node:assert/strict';
import { test } from 'node:test';
import { acaoDoPlano, linkDePagamento, PLANOS } from '../src/config/planos.js';

const [pro, elite] = PLANOS;
const assina = (plano, resto = {}) => ({
  assinante: true, plano, renova: true, status: 'ativa', origem: 'kiwify', frequencia: 'monthly', acesso_ate: '2027-01-20T03:00:00+00:00', ...resto,
});
const botoes = (assinatura, periodo = 'mensal') => [acaoDoPlano(pro, periodo, assinatura), acaoDoPlano(elite, periodo, assinatura)];

test('quem não assina pode pagar, e quem já pagou e só falta confirmar o e-mail não pode pagar de novo', () => {
  assert.deepEqual(botoes(null), ['assinar', 'assinar']);
  assert.deepEqual(botoes({ assinante: false, confirmar_email: false }), ['assinar', 'assinar']);
  assert.deepEqual(botoes({ assinante: false, confirmar_email: true }), ['ver', 'ver']);
});

test('quem assina pode subir de plano, mas não paga duas vezes pelo mesmo nem por um menor', () => {
  assert.deepEqual(botoes(assina('pro')), ['atual', 'mudar']);
  assert.deepEqual(botoes(assina('pro'), 'anual'), ['mudar', 'mudar']);
  assert.deepEqual(botoes(assina('elite')), ['ver', 'atual']);
  assert.deepEqual(botoes(assina('elite', { frequencia: 'annually' }), 'anual'), ['ver', 'atual']);
});

test('quem cancelou pode voltar; quem está em atraso regulariza a assinatura que já tem', () => {
  assert.deepEqual(botoes(assina('pro', { renova: false, status: 'cancelada' })), ['assinar', 'assinar']);
  assert.deepEqual(botoes(assina('pro', { renova: false, status: 'atrasada' })), ['atual', 'ver']);
});

test('administrador e cortesia sem prazo não recebem oferta', () => {
  assert.deepEqual(botoes({ assinante: true, plano: 'admin', renova: false, status: null, acesso_ate: null }), ['ver', 'ver']);
  assert.deepEqual(botoes(assina('elite', { renova: false, origem: 'cortesia', acesso_ate: null })), ['ver', 'atual']);
});

test('o link leva o código da conta, e nunca dados pessoais', () => {
  assert.equal(linkDePagamento(pro, 'mensal', 'abc-1'), 'https://pay.kiwify.com.br/RfgfSyr?s1=abc-1');
  assert.equal(linkDePagamento(elite, 'anual', null), 'https://pay.kiwify.com.br/krX1FV3');
});
