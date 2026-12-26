import { EMPRESA } from '../config/site';

/** Como falar com o responsável pelo site, com os dados de src/config/site.js. */
export default function Contato() {
  const { nome, documento, email, endereco } = EMPRESA;
  return (
    <p>
      {nome && <>Responsável: <strong>{nome}</strong>{documento && `, ${documento}`}{endereco && `, ${endereco}`}. </>}
      {email
        ? <>Fale com a gente pelo e-mail <a href={`mailto:${email}`}>{email}</a>.</>
        : 'Fale com a gente pelo e-mail de suporte que aparece na página de pagamento e no comprovante da Kiwify.'}
    </p>
  );
}
