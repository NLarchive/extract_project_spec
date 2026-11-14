export const handler = async (value: number): Promise<number> => {
  return helper(value);
};
export function helper(value: number): number {
  return value;
}
export class Service {
  async run(value: number): Promise<number> {
    return helper(value);
  }
}
