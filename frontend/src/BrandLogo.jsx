import './BrandLogo.css'

// A janela SVG mostra apenas a marca horizontal da prancha original.
// Preserva a imagem recebida, sem redesenhar o símbolo ou a tipografia.
export default function BrandLogo() {
  return <svg className="brand-logo" viewBox="85 225 1370 325" role="img" aria-label="Unusual Ads" focusable="false">
    <image href={`${import.meta.env.BASE_URL}brand/unusual-ads.png`} width="1536" height="1024" />
  </svg>
}
