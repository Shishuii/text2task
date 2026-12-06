Source: https://raw.githubusercontent.com/val-iisc/MirrorVerse/HEAD/README.md
Fetched: 2026-12-06 with vtf.agents.tools.fetch_source


 MirrorVerse: Pushing Diffusion Models to Realistically Reflect the World 
 CVPR 2025 
 
 Ankit Dhiman   1,2 * 
    ·
     Manan Shah   1 * 
    ·
     R Venkatesh Babu   1 
 
 
 *  Equal Contribution  
 1  Vision and AI Lab, IISc Bangalore  
 2  Samsung R & D Institute India - Bangalore
 
 
 
 
 
 
 
 
 
 
 
 

---

## 🧠 Overview

**MirrorVerse** builds upon our prior work *Reflecting Reality*, pushing the frontier of mirror reflection generation by adding diversity in the synthetic dataset creation pipeline and leveraging curriculum learning for generalizing to real-world scenes.

We introduce **SynMirrorV2**, a large-scale synthetic dataset containing **207K** samples with full scene geometry, including depth maps, normal maps, and segmentation masks. **SynMirrorV2** has high-fidelity training samples featuring variable object poses, occlusions, and multi-object setups.


---

## 🚀 Highlights

- 📦 **SynMirrorV2 Dataset**: 207K synthetic samples with diverse object configurations and camera poses.
- 🧩 **Curriculum Learning Strategy**: a curriculum learning strategy that progressively adapts to complex scenarios, enabling state-of-the-art model to generalize better to real-world reflections.
- 🖼️ **Multi-object Reflection Generation**: First approach to effectively handle complex multi-object mirror scenes.
- 📊 **Robust Benchmarks**: Demonstrates strong quantitative and qualitative gains over previous SOTA.

---

## 🗓️ TODO

- [X] [14/07/2025] 🔥 ~~Release the SynMirrorV2 Dataset~~
- [X] Release 🔥 ~~checkpoints trained on SynMirrorV2~~ [Link](#-checkpoint-details)
- [X]  [07/06/2025] 🔥 ~~Release codebase for creating synthetic dataset~~ [Link](BlenderProc/reflection/README.md)
- [] Add interactive notebook demo for inference

---

## 💾 Checkpoint Details

The following table summarizes the key checkpoints mentioned in the project, along with their links and descriptions.

| Checkpoint Name                                  | Link                                                                  | Description                                                                                                                                                                                                                                                                                                                         |
| :----------------------------------------------- | :----------------------------------------------------------------------------------- | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **MirrorFusion-v2** | [Google Drive](https://drive.google.com/drive/folders/1T0ldC8xIo4Z-LJ0em5SkpZAYiI49TjcC?usp=sharing) | This checkpoint is trained on single and multiple objects from [SynMirrorV2](https://huggingface.co/datasets/ankitIIsc/SynMirrorV2).                                                                                                          |                                 |
| **MirrorFusion-v2-MSD** | [Google Drive](https://drive.google.com/drive/folders/1raz52DndBbkyEIIQn1IFUA_56tgYCagz?usp=sharing) | This checkpoint is finetuned on real-world [MSD](https://mhaiyang.github.io/ICCV2019_MirrorNet/index) dataset.                                                                                                          |                                 |

## 🤝🏼 Citation
```
@inproceedings{dhiman2025mirrorverse,
  title={MirrorVerse: Pushing Diffusion Models to Realistically Reflect the World},
  author={Dhiman, Ankit and Shah, Manan and Babu, R Venkatesh},
  booktitle={Proceedings of the Computer Vision and Pattern Recognition Conference},
  pages={11239--11249},
  year={2025}
}
```

## 💖 Acknowledgements

This work builds on the foundation of [Reflecting Reality](https://github.com/val-iisc/Reflecting-Reality). We also thank the developers of [BlenderProc](https://github.com/DLR-RM/BlenderProc), [diffusers](https://github.com/huggingface/diffusers), and [SAM](https://github.com/facebookresearch/segment-anything) for their amazing tools and libraries.
