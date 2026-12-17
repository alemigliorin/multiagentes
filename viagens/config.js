// Dados do projeto no Supabase. Em produção este arquivo é gerado no build da imagem (Dockerfile),
// com as mesmas variáveis NEXT_PUBLIC_SUPABASE_* do frontend do Multiagentes.
// A chave "anon"/"publishable" é feita para ficar no navegador: quem protege os dados
// são as regras do banco (sql/schema.sql). Nunca coloque aqui a chave "service_role".
// Com os dois campos vazios, o site abre em modo demonstração, salvando só neste navegador.
// apiUrl: endereço do backend do Multiagentes, onde roda o Planejador de Viagens. Vazio, os botões dele não aparecem.
export const CONFIG = {
  supabaseUrl: '',
  supabaseKey: '',
  apiUrl: '',
};
