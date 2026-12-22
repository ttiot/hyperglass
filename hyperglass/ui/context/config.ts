import { createContext, useContext } from 'react';

import type { Config } from '~/types';

export const HyperglassContext = createContext<Config>({} as Config);

/**
 * Get the current configuration.
 */
export const useConfig = (): Config => useContext(HyperglassContext);
