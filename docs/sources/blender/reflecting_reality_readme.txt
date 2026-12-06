Source: https://raw.githubusercontent.com/val-iisc/Reflecting-Reality/HEAD/README.md
Fetched: 2026-12-06 with vtf.agents.tools.fetch_source


 Reflecting Reality: Enabling Diffusion Models to Produce Faithful Mirror Reflections 
 3DV 2025 
 
 Ankit Dhiman   1,2 * 
    ·
     Manan Shah   1 * 
    ·
     Rishubh Parihar   1 
    ·
     Yash Bhalgat   3 
    ·
     Lokesh R Boregowda 
    ·
     R Venkatesh Babu   1 
 
 
 *  Equal Contribution
     
 1  Vision and AI Lab, IISc Bangalore
     
 2  Samsung R & D Institute India - Bangalore
     
 3  Visual Geometry Group, University of Oxford
     
 
 
 
 
 
 
 
 
 
 

## 🗓️ TODO
- [X] [4/1/2025] 🔥 Release the training, inference and evaluation codes
- [X] [07/06/2025] 🔥 Release the dataset generation code [MirrorVerse](https://github.com/val-iisc/MirrorVerse)
- [x] [02/06/2025] Release the [checkpoints](https://github.com/val-iisc/Reflecting-Reality/tree/main/MirrorFusion#-checkpoint-details)
- [X] [22/10/2024] 🔥 Release the [dataset](https://huggingface.co/datasets/cs-mshah/SynMirror)
- [X] [24/9/2024] 🔥 Release the [paper](https://arxiv.org/abs/2409.14677) and [project page](https://val.cds.iisc.ac.in/reflecting-reality.github.io/)

## 📖 Abstract

We tackle the problem of generating highly realistic and plausible mirror reflections using diffusion-based generative models. We formulate this problem as an image inpainting task, allowing for more user control over the placement of mirrors during the generation process. To enable this, we create **SynMirror**, a large-scale dataset of diverse synthetic scenes with objects placed in front of mirrors. **SynMirror** contains around $198K$ samples rendered from $66K$ unique 3D objects, along with their associated depth maps, normal maps and instance-wise segmentation masks, to capture relevant geometric properties of the scene. Using this dataset, we propose a novel depth-conditioned inpainting method called **MirrorFusion**, which generates high-quality geometrically consistent and photo-realistic mirror reflections given an input image and a mask depicting the mirror region. **MirrorFusion** outperforms state-of-the-art methods on **SynMirror**, as demonstrated by extensive quantitative and qualitative analysis. To the best of our knowledge, we are the first to successfully tackle the challenging problem of generating controlled and faithful mirror reflections of an object in a scene using diffusion based models. **SynMirror** and **MirrorFusion** open up new avenues for image editing and augmented reality applications for practitioners and researchers alike.

## Structure

```
MirrorFusion/ -> contains the code used for training and evaluating MirrorFusion. Check the README.
```

## 🤝🏼 Cite Us

```
@inproceedings{reflecting,
  title   = {Reflecting Reality: Enabling Diffusion Models to Produce Faithful Mirror Reflections},
  author  = {Ankit Dhiman* and Manan Shah* and Rishubh Parihar and Yash Bhalgat and Lokesh R Boregowda and R Venkatesh Babu},
  year    = {2025},
  booktitle = {3DV}
}
```

## 💖 Acknowledgements

Our code is built on top of [BrushNet](https://github.com/TencentARC/BrushNet), [diffusers](https://github.com/huggingface/diffusers) and [BlenderProc](https://github.com/DLR-RM/BlenderProc). We would like to thank all the contributors of these projects. We would also like to thank [Om Rastogi](https://github.com/omrastogi) for setting up the SAM codebase and adapting it for our use to compute the IoU metrics.
