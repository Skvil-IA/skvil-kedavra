import { ui, defaultLang, type Lang } from './ui';

export function useTranslations(lang: Lang) {
  return function t(key: string): string {
    return ui[lang][key] || ui[defaultLang][key] || key;
  };
}

export function getHtmlLang(lang: Lang): string {
  return lang === 'pt-br' ? 'pt-BR' : 'en';
}
