Source: https://raw.githubusercontent.com/princeton-vl/infinigen/HEAD/README.md
Fetched: 2026-12-06 with vtf.agents.tools.fetch_source


 
 
 

# [Infinigen: Infinite Photorealistic Worlds Using Procedural Generation](https://infinigen.org)

[**Getting Started**](#getting-started)
| [**Website**](https://infinigen.org/)
| [**Intro Video**](https://www.youtube.com/watch?v=6tgspeI-GHY)
| [**Papers**](#papers)
| [**Documentation**](#documentation)
| [**Contributing**](#contributing)

 
   
 

## Getting Started

### Getting Started with Infinigen V2

 
 
 
 
 
 
 
 

See getting-started instructions for Infinigen-V2 in our [hosted documentation](https://infinigen.cs.princeton.edu/docs/latest/index.html)

### Generate Articulated Sim Assets: Getting Started with Infinigen Articulated

 
 
 

See Installation and Exporting-to-Simulators instructions on our [articulated-stable](https://github.com/princeton-vl/infinigen/blob/articulated-stable/README.md) version, or on [initial release](https://github.com/princeton-vl/infinigen/blob/articulated-initial/README.md) or [latest](docs/simulation/ExportingToSimulators.md)

### Hello Room: Getting Started with Infinigen Indoors

 
 
 
 
 
 

See Installation and Hello-Room instructions on our [indoors-stable](https://github.com/princeton-vl/infinigen/blob/indoors-stable/README.md) version, or on [initial release](https://github.com/princeton-vl/infinigen/blob/indoors-initial/README.md) or [latest](docs/HelloRoom.md)

### Hello World: Getting Started with Infinigen Nature

 
 
 
 
 
 

See Installation and Hello-World instructions on our [nature-stable](https://github.com/princeton-vl/infinigen/blob/nature-stable/README.md) version, or on [initial release](https://github.com/princeton-vl/infinigen/blob/nature-initial/README.md) or [latest](docs/HelloWorld.md)

## Papers

If you use Infinigen in your work, please cite our academic papers:

 Infinite Photorealistic Worlds using Procedural Generation 
 
 Alexander Raistrick *, 
 Lahav Lipson *, 
 Zeyu Ma * (*equal contribution, alphabetical order)  
 Lingjie Mei , 
 Mingzhe Wang , 
 Yiming Zuo , 
 Karhan Kayan , 
 Hongyu Wen , 
 Beining Han ,  
 Yihan Wang , 
 Alejandro Newell , 
 Hei Law , 
 Ankit Goyal , 
 Kaiyu Yang , 
 Jia Deng 
Conference on Computer Vision and Pattern Recognition (CVPR) 2023
 
 

```
@inproceedings{infinigen2023infinite,
  title={Infinite Photorealistic Worlds Using Procedural Generation},
  author={Raistrick, Alexander and Lipson, Lahav and Ma, Zeyu and Mei, Lingjie and Wang, Mingzhe and Zuo, Yiming and Kayan, Karhan and Wen, Hongyu and Han, Beining and Wang, Yihan and Newell, Alejandro and Law, Hei and Goyal, Ankit and Yang, Kaiyu and Deng, Jia},
  booktitle={Proceedings of the IEEE/CVF Conference on Computer Vision and Pattern Recognition},
  pages={12630--12641},
  year={2023}
}
```

 
 Infinigen Indoors: Photorealistic Indoor Scenes using Procedural Generation 
 
 
 Alexander Raistrick *, 
   Lingjie Mei *, 
   Karhan Kayan *, (*equal contribution, random order)  
 David Yan , 
   Yiming Zuo , 
   Beining Han , 
   Hongyu Wen , 
   Meenal Parakh ,  
 Stamatis Alexandropoulos , 
   Lahav Lipson , 
   Zeyu Ma ,
   Jia Deng 
  Conference on Computer Vision and Pattern Recognition (CVPR) 2024
 

```
@inproceedings{infinigen2024indoors,
    author    = {Raistrick, Alexander and Mei, Lingjie and Kayan, Karhan and Yan, David and Zuo, Yiming and Han, Beining and Wen, Hongyu and Parakh, Meenal and Alexandropoulos, Stamatis and Lipson, Lahav and Ma, Zeyu and Deng, Jia},
    title     = {Infinigen Indoors: Photorealistic Indoor Scenes using Procedural Generation},
    booktitle = {Proceedings of the IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR)},
    month     = {June},
    year      = {2024},
    pages     = {21783-21794}
}
```

 
 Infinigen-Articulated: Procedural Generation of Articulated Simulation Assets 
 
 
  Abhishek Joshi ,
   Beining Han ,
   Jack Nugent ,
   Max Gonzalez Saez-Diez ,
   
 Yiming Zuo ,
   Jonathan Liu ,
   Hongyu Wen ,
   Stamatis Alexandropoulos ,
   Karhan Kayan ,
   Anna Calveri ,
   
 Tao Sun ,
   Gaowen Liu ,
   Yi Shao ,
   Alexander Raistrick ,
   Jia Deng 
 
 

```
@misc{joshi2025articulated,
      title={Procedural Generation of Articulated Simulation-Ready Assets}, 
      author={Abhishek Joshi and Beining Han and Jack Nugent and Max Gonzalez Saez-Diez and Yiming Zuo and Jonathan Liu and Hongyu Wen and Stamatis Alexandropoulos and Karhan Kayan and Anna Calveri and Tao Sun and Gaowen Liu and Yi Shao and Alexander Raistrick and Jia Deng},
      year={2025},
      eprint={2505.10755},
      archivePrefix={arXiv},
      primaryClass={cs.RO},
      url={https://arxiv.org/abs/2505.10755}, 
}
```

 
 ProcFunc: Function-Oriented Abstractions for Procedural 3D Generation in Python 
 
 
 Alexander Raistrick , 
   Karhan Kayan , 
   Jack Nugent , 
   David Yan , 
   Lingjie Mei , 
   Meenal Parakh ,  
 Hongyu Wen , 
   Dylan Li , 
   Yiming Zuo , 
   Erich Liang , 
   Jia Deng 
  arXiv 2026
 

```
@misc{raistrick2026procfunc,
      title={ProcFunc: Function-Oriented Abstractions for Procedural 3D Generation in Python}, 
      author={Alexander Raistrick and Karhan Kayan and Jack Nugent and David Yan and Lingjie Mei and Meenal Parakh and Hongyu Wen and Dylan Li and Yiming Zuo and Erich Liang and Jia Deng},
      year={2026},
      eprint={2604.26943},
      archivePrefix={arXiv},
      primaryClass={cs.CV},
      url={https://arxiv.org/abs/2604.26943}, 
}
```

## Documentation

- [Installation Guide](docs/Installation.md)
- ["Hello World": Generate your first Infinigen-Nature scene](docs/HelloWorld.md)
- ["Hello Room": Generate your first Infinigen-Indoors scene](docs/HelloRoom.md)
- [Configuring Infinigen](docs/ConfiguringInfinigen.md)
- [Configuring Cameras](docs/ConfiguringCameras.md)
- [Downloading pre-generated data](docs/PreGeneratedData.md)
- [Generating individual assets](docs/GeneratingIndividualAssets.md)
- [Exporting to external fileformats (OBJ, OpenUSD, etc)](docs/ExportingToExternalFileFormats.md)
- [Add external assets to indoor scenes](docs/StaticAssets.md)
- [Extended ground-truth](docs/GroundTruthAnnotations.md)
- [Implementing new materials & assets](docs/ImplementingAssets.md)
- [Generating fluid simulations](docs/GeneratingFluidSimulations.md)
- [Exporting to physics simulation](docs/ExportingToSimulators.md)

Please see our [project roadmap](https://infinigen.org/roadmap) and follow us at [https://twitter.com/PrincetonVL](https://twitter.com/PrincetonVL) for updates. 

## Contributing

We welcome contributions! You can contribute in many ways:
- **Contribute code to this repository** - We welcome code contributions. More guidelines coming soon.
- **Contribute procedural generators** - `infinigen/nodes/node_transpiler/dev_script.py` provides tools to convert artist-friendly [Blender Nodes](https://docs.blender.org/manual/en/2.79/render/blender_render/materials/nodes/introduction.html) into python code. Tutorials and guidelines coming soon.
- **Contribute pre-generated data** - Anyone can contribute their computing power to create data and share it with the community. Please stay tuned for a repository of pre-generated data.

### Getting Help

Please post this repository's Github Issues page for help. Please run your command with `--debug`, and let us know:
- What is your computing setup, including OS version, CPU, RAM, GPU(s) and any drivers?
- What version of the code are you using (link a commit hash), and what if any modifications have you made (new configs, code edits)
- What exact command did you run?
- What were the output logs of the command you ran? 
    - If using `manage_jobs`, look in `outputs/MYJOB/MYSEED/logs/` to find the right one.
    - What was the exact python error and stacktrace, if applicable?

### Acknowledgements

Infinigen wouldn't be possible without the fantastic work of the [Blender Foundation](https://www.blender.org/) and it's open-source contributors. Infinigen uses many open source projects, with special thanks to [Land-Lab](https://github.com/landlab/landlab), [BlenderProc](https://github.com/DLR-RM/BlenderProc) [Blender-FLIP-Fluids](https://github.com/rlguy/Blender-FLIP-Fluids) and [Blender-Differential-Growth](https://github.com/inca/blender-differential-growth).

We thank [Thomas Kole](https://blenderartists.org/u/ThomasKole) for providing procedural clouds.

We learned tremendously from online tutorials of 
[Andrew Price](https://www.youtube.com/channel/UCOKHwx1VCdgnxwbjyb9Iu1g),
[Artisans of Vaul](https://www.youtube.com/@ArtisansofVaul),
[Bad Normals](https://www.youtube.com/@BadNormals),
[Blender Tutorial Channel](https://www.youtube.com/@BlenderTutorialChannel),
[blenderbitesize](https://www.youtube.com/@blenderbitesize),
[Blendini](http://www.youtube.com/watch?v=sHr8LjfX09c),
[Bradley Animation](https://www.youtube.com/@bradleyanimation120),
[CGCookie](https://www.youtube.com/watch?v=lPAYX8z9i8M),
[CGRogue](https://www.youtube.com/@PixelicaCG),
[Creative Shrimp](https://www.youtube.com/@CreativeShrimp),
[CrowdRender](https://www.youtube.com/@Crowdrender),
[Dr. Blender](https://www.youtube.com/@DrBlender),
[HEY Pictures](https://www.youtube.com/channel/UCo5rv1z-PPrCh-C7OvO2VAA),
[Ian Hubert](https://www.youtube.com/@IanHubert2),
[Kev Binge](https://www.youtube.com/@KevBinge),
[Lance Phan](https://www.youtube.com/@LancePhan),
[MaxEdge](https://www.youtube.com/@MaxEdge420),
[Mr. Cheebs](https://www.youtube.com/@MrCheebs),
[PixelicaCG](https://www.youtube.com/@PixelicaCG),
[Polyfjord](https://www.youtube.com/@Polyfjord),
[Robbie Tilton](https://www.youtube.com/@RobbieTilton),
[Ryan King Art](https://www.youtube.com/@RyanKingArt),
[Sam Bowman](https://www.youtube.com/@snow_mamba) and
[yogigraphics](https://www.youtube.com/@yojigraphics).
These tutorials provided procedural generators for our early experimentation and served as inspiration for our own implementations in the official release of Infinigen. They are acknowledged in file header comments where applicable. 

Infinigen has evolved significantly since the version described in our CVPR paper. It now features some procedural code obtained from the internet under CC-0 licenses, which are marked with code comments where applicable - no such code was present in the system for the CVPR version.
