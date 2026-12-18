/**
 * Campo só de dígitos (ex.: nº de registro), sem as setinhas do
 * <input type="number">: elas mudavam o valor sem querer ao rolar o mouse
 * em cima do campo. inputMode="numeric" mantém o teclado numérico no celular.
 * Aceita as mesmas props de um <input>; o onChange recebe só dígitos.
 */
export default function CampoNumero({ onChange, ...props }) {
  return (
    <input
      type="text"
      inputMode="numeric"
      autoComplete="off"
      {...props}
      onChange={(e) => {
        const digitos = e.target.value.replace(/\D/g, "");
        if (digitos !== e.target.value) e.target.value = digitos;
        onChange?.(e);
      }}
    />
  );
}
