import { Link } from 'react-router-dom';

export default function Logo({ para = '/' }) {
  return (
    <Link to={para} className="logo" aria-label="InvestorIA, página inicial">
      <img src="/logo-128.png" alt="" width="34" height="34" />
      <span>Investor<b>IA</b></span>
    </Link>
  );
}
