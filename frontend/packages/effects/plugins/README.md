# @vben/plugins

该目录用于存放项目中仍然需要按子路径加载的第三方插件。当前基础工程只保留 `motion` 插件。

## 注意

所有的第三方插件都必须以 `subpath` 形式引入，例：

以 `motion` 为例，引入方式如下：

**packages.json**

```json
"exports": {
    "./motion": {
      "types": "./src/motion/index.ts",
      "default": "./src/motion/index.ts"
    }
  }
```

**使用方式**

```ts
import { MotionPlugin } from '@vben/plugins/motion';
```

这样做的好处是，应用可以自行选择是否使用插件，而不会因为插件的引入及副作用而导致打包体积增大，只引入需要的插件即可。
