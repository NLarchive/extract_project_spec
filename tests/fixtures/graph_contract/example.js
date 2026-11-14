export const arrow = () => {
  return target();
};
export function target() {
  return 1;
}
export class Widget {
  method() {
    return target();
  }
}
