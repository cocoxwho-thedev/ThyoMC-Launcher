#!/usr/bin/env python3
"""Compare named feature holders and tags and ordered world mutations with pinned vanilla."""
import argparse
import json
import os
from pathlib import Path
import platform
import random
import subprocess
try:
    from . import lab,test_rust_parity as base
except ImportError:
    import lab
    import test_rust_parity as base


def catalog():
    encode=lambda value:json.dumps(value,separators=(',',':'))
    features={'cxw_x_thyo:no_op':{'type':'no_op'},'cxw_x_thyo:island':{'type':'end_island'},'cxw_x_thyo:platform':{'type':'end_platform'},'cxw_x_thyo:void':{'type':'void_start_platform'},'minecraft:noop':{'type':'no_op'}}
    features['cxw_x_thyo:fill']={'type':'fill_layer','height':1,'state':{'id':'oak_log','properties':{'axis':'x'}}}
    features['cxw_x_thyo:replace']={'type':'replace_single_block','targets':[{'target':{'predicate_type':'random_block_match','block':'stone','probability':0.5},'state':'gold_ore'},{'target':{'predicate_type':'block_match','block':'oak_log'},'state':{'id':'water','properties':{'level':'1'}}}]}
    features['cxw_x_thyo:scatter']={'type':'scattered_ore','targets':[{'target':{'predicate_type':'block_match','block':'stone'},'state':'iron_ore'}],'size':8,'discard_chance_on_air_exposure':0.5}
    placed={
        'cxw_x_thyo:a_noop':{'feature':'cxw_x_thyo:no_op','placement':[]},
        'cxw_x_thyo:b_false':{'feature':'cxw_x_thyo:no_op','placement':[{'type':'count','count':0}]},
        'cxw_x_thyo:c_island':{'feature':'cxw_x_thyo:island','placement':[{'type':'in_square'}]},
        'cxw_x_thyo:d_platform':{'feature':'cxw_x_thyo:platform','placement':[{'type':'offset','x':1,'y':2,'z':-1}]},
        'cxw_x_thyo:e_nested':{'feature':{'type':'simple_random_selector','features':['cxw_x_thyo:c_island','cxw_x_thyo:d_platform','cxw_x_thyo:b_false']},'placement':[{'type':'count','count':2}]},
        'minecraft:noop':{'feature':'minecraft:noop','placement':[]},
        'cxw_x_thyo:h_scatter':{'feature':'cxw_x_thyo:scatter','placement':[]},
        'cxw_x_thyo:f_fill':{'feature':'cxw_x_thyo:fill','placement':[{'type':'in_square'}]},
        'cxw_x_thyo:g_replace':{'feature':'cxw_x_thyo:replace','placement':[{'type':'count','count':2},{'type':'in_square'},{'type':'height_range','height':{'absolute':-63}}]},
    }
    placed['cxw_x_thyo:i_filtered']={'feature':'cxw_x_thyo:replace','placement':[{'type':'count','count':3},{'type':'block_predicate_filter','predicate':{'type':'matching_blocks','blocks':['stone','oak_log']}}]}
    placed['cxw_x_thyo:j_scan']={'feature':'cxw_x_thyo:replace','placement':[{'type':'environment_scan','direction_of_search':'down','target_condition':{'type':'matching_blocks','blocks':'stone'},'allowed_search_condition':{'type':'not','predicate':{'type':'matching_blocks','blocks':'obsidian'}},'max_steps':8}]}
    placed['cxw_x_thyo:k_volume']={'feature':'cxw_x_thyo:no_op','placement':[{'type':'block_predicate_filter','predicate':{'type':'volume_match','min':[-1,0,-1],'max':[1,1,1],'match':{'type':'not','predicate':{'type':'matching_blocks','blocks':'air'}}}}]}
    placed['cxw_x_thyo:l_fluids']={'feature':{'type':'replace_single_block','targets':[{'target':{'predicate_type':'block_match','block':'water'},'state':'stone'}]},'placement':[{'type':'count','count':3},{'type':'block_predicate_filter','predicate':{'type':'matching_fluids','fluids':['flowing_water']}}]}
    placed['cxw_x_thyo:m_fluid_sequence']={'feature':{'type':'sequence','features':[{'feature':{'type':'fill_layer','height':128,'state':{'id':'water','properties':{'level':'1'}}},'placement':[]},'cxw_x_thyo:l_fluids']},'placement':[]}
    tags={
        'cxw_x_thyo:nonempty':{'values':['cxw_x_thyo:a_noop','cxw_x_thyo:c_island','cxw_x_thyo:d_platform','cxw_x_thyo:c_island']},
        'cxw_x_thyo:empty':{'values':[]},
        'cxw_x_thyo:nested':{'values':['#cxw_x_thyo:nonempty','cxw_x_thyo:e_nested','cxw_x_thyo:f_fill','cxw_x_thyo:g_replace','cxw_x_thyo:h_scatter','cxw_x_thyo:i_filtered','cxw_x_thyo:j_scan','cxw_x_thyo:k_volume','cxw_x_thyo:m_fluid_sequence']},
        'cxw_x_thyo:optional':{'values':[{'id':'cxw_x_thyo:missing','required':False},'cxw_x_thyo:a_noop']},
        'cxw_x_thyo:invalid':{'values':['cxw_x_thyo:missing']},
    }
    features['cxw_x_thyo:overlay']={'type':'overlay','features':[{'feature':{'type':'no_op'},'placement':[{'type':'count','count':0}]},{'feature':{'type':'end_island'},'placement':[{'type':'in_square'}]},{'feature':{'type':'end_platform'},'placement':[]}]}
    placed['cxw_x_thyo:n_overlay']={'feature':'cxw_x_thyo:overlay','placement':[{'type':'count','count':2}]}
    features['cxw_x_thyo:composite']={'type':'sequence','features':'#cxw_x_thyo:nested'}
    return {key:{name:encode(value) for name,value in values.items()} for key,values in [('features',features),('placed',placed),('tags',tags)]}


def definitions():
    inline={'feature':'cxw_x_thyo:island','placement':[]}
    for root in [*catalog()['features'],'noop',':noop','cxw_x_thyo:missing','#cxw_x_thyo:no_op','CXW_X_THYO_SYSTEM:no_op',None,False,[]]:yield False,root
    for root in [*catalog()['placed'],'noop',':noop','cxw_x_thyo:missing','#cxw_x_thyo:nonempty',inline,{'feature':'cxw_x_thyo:composite','placement':[{'type':'count','count':2}]}]:yield True,root
    for values in ['cxw_x_thyo:c_island','#cxw_x_thyo:nonempty','#cxw_x_thyo:empty','#cxw_x_thyo:nested','#cxw_x_thyo:optional','#cxw_x_thyo:invalid','#cxw_x_thyo:missing',[],['cxw_x_thyo:c_island','cxw_x_thyo:c_island'],['cxw_x_thyo:a_noop','cxw_x_thyo:b_false','cxw_x_thyo:c_island'],['cxw_x_thyo:c_island',inline],[inline,'cxw_x_thyo:c_island'],inline]:
        for kind in ['sequence','overlay','simple_random_selector']:yield False,{'type':kind,'features':values}
    for name in ['cxw_x_thyo:e_nested','cxw_x_thyo:b_false','cxw_x_thyo:missing']:
        yield False,{'type':'random_boolean_selector','feature_true':name,'feature_false':inline}
        yield False,{'type':'random_selector','features':[{'feature':name,'chance':0.5}],'default':'cxw_x_thyo:d_platform'}
        yield False,{'type':'weighted_random_selector','features':[{'data':name,'weight':0},{'data':'cxw_x_thyo:d_platform','weight':1}]}
    for blocks in [[],['stone','stone','water'],['missing'],'missing','#missing',['#tag'],None]:
        yield True,{'feature':'cxw_x_thyo:replace','placement':[{'type':'block_predicate_filter','predicate':{'type':'matching_blocks','blocks':blocks}}]}
    for fluids in ['empty','water','flowing_water','lava',[],['water','flowing_water'],'missing','#missing',['#water'],None]:
        yield True,{'feature':'cxw_x_thyo:replace','placement':[{'type':'block_predicate_filter','predicate':{'type':'matching_fluids','fluids':fluids}}]}


def corpus():
    for legacy in [False,True]:
        for seed in [0,-1,0x123456789abcdef]:
            for placed,definition in definitions():
                for fail in [-1,0,7]:
                    for reject in [0,3]:
                        for worldgen in [False,True]:
                            yield {'worldgen':worldgen,'definition':json.dumps(definition,separators=(',',':')),'placed_root':placed,'origin':[15,64,15],'legacy':legacy,'seed':seed,'reject':reject,'fail':fail,'repeats':2}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--prepare",action="store_true");args=parser.parse_args()
    build=lab.LOCAL/"rust-feature-catalog-parity";build.mkdir(parents=True,exist_ok=True)
    report_path=build/"report.json";report_path.unlink(missing_ok=True)
    if args.prepare:lab.prepare()
    lock,jars,libraries=base.verify_artifacts()
    oracle=lab.ROOT/"mods/cxw-x-thyo/src/test/java/dev/cxwxthyo/parity/VanillaFeatureCatalogOracle.java"
    helper=oracle.with_name("VanillaPlacementOracle.java")
    state_helper=oracle.with_name("VanillaBlockStateCodecOracle.java")
    sources=[oracle,helper,state_helper,Path(__file__),lab.ROOT/"tools/test_worldgen_parity.py",lab.ROOT/"tools/test_rust_parity.py",lab.ROOT/"tools/lab.py",lab.ROOT/"Cargo.toml",lab.ROOT/"Cargo.lock",lab.ROOT/"crates/cxw-x-thyo-core/Cargo.toml",lab.ROOT/"crates/cxw-x-thyo-world/Cargo.toml",
             *sorted((lab.ROOT/"crates/cxw-x-thyo-core/src").rglob("*.rs")),*sorted((lab.ROOT/"crates/cxw-x-thyo-world/src").rglob("*.rs")),lab.ROOT/"crates/cxw-x-thyo-world/examples/probe/feature_catalog_fixture.rs"]
    tested_sources=base.source_hashes(sources)
    fixtures=list(corpus());inputs=build/"inputs.txt";inputs.write_text("".join(json.dumps(f,separators=(",",":"))+"\n" for f in fixtures),encoding="utf-8")
    resources=build/"catalog.json";resources.write_text(json.dumps(catalog(),separators=(",",":")),encoding="utf-8")
    fixture_paths=[inputs,resources];tested_fixtures=base.source_hashes(fixture_paths);classes=build/"classes";classes.mkdir(exist_ok=True)
    def run(command,name):
        with (build/(name+".log")).open("w",encoding="utf-8") as log:base.run(list(map(str,command)),stdout=log,stderr=subprocess.STDOUT)
    dependency_path=os.pathsep.join(map(str,libraries))
    run(["javac","--release",lock["minecraft"]["java_major"],"-proc:none","-cp",str(jars["server"])+os.pathsep+dependency_path,"-d",classes,oracle,helper,state_helper],"compile-java")
    for side,jar in jars.items():
        path=build/f"facts-{side}.json"
        run(["java","-Xmx512M","-cp",os.pathsep.join([str(classes),str(jar),dependency_path]),"dev.cxwxthyo.parity.VanillaFeatureCatalogOracle","export",path],side+"-export")
        fixture_paths.append(path)
    if json.loads((build/"facts-client.json").read_text())!=json.loads((build/"facts-server.json").read_text()):raise ValueError("reference feature block states differ")
    tested_fixtures=base.source_hashes(fixture_paths)
    run(["cargo","build","--profile","fast","-p","cxw-x-thyo-world","--example","world_probe"],"compile-rust")
    metadata=json.loads(subprocess.check_output(["cargo","metadata","--no-deps","--format-version","1"],cwd=lab.ROOT,text=True))
    binary=Path(metadata["target_directory"])/"fast/examples"/("world_probe.exe" if os.name=="nt" else "world_probe")
    run([binary,"feature_catalog_fixture",build],"rust")
    references=[]
    for side,jar in jars.items():
        reference=build/f"{side}.txt"
        run(["java","-Xmx512M","-cp",os.pathsep.join([str(classes),str(jar),dependency_path]),"dev.cxwxthyo.parity.VanillaFeatureCatalogOracle",side,build],side)
        matched=base.compare(reference,build/"rust.txt")
        references.append({"side":side,"jar_sha256":lab.digest(jar,"sha256"),"output_sha256":lab.digest(reference,"sha256"),"matched_output_lines":matched})
        print(f"{side}: {matched:,} feature-catalog output lines match Rust",flush=True)
    base.ensure_sources_unchanged(sources,tested_sources);base.ensure_sources_unchanged(fixture_paths,tested_fixtures)
    report={"schema":1,"minecraft":lock["minecraft"]["version"],"manifest_sha1":lock["minecraft"]["manifest_sha1"],"platform":platform.platform(),
            "java":subprocess.check_output(["java","--version"],text=True).splitlines()[0],"rustc":subprocess.check_output(["rustc","--version"],text=True).strip(),
            "fixtures":len(fixtures),"worldgen_random_modes":[False,True],"basic_features":3,"composition_features":7,"definitions":len(list(definitions())),"block_states":35723,"configured_block_features":3,"named_features":len(catalog()["features"]),"named_placed_features":len(catalog()["placed"]),"tag_files":len(catalog()["tags"]),"requested_placements":sum(f["repeats"] for f in fixtures),
            "sources_sha256":tested_sources,"fixtures_sha256":tested_fixtures,"rust_output_sha256":lab.digest(build/"rust.txt","sha256"),"references":references,
            "scope":"Actual Feature.CODEC and PlacedFeature.CODEC bind named and inline holders through RegistryOps and registered feature/placed-feature snapshots. Native TagLoader resolves ordered nested, duplicate, empty, optional-missing and required-missing placed-feature tags. Overlay accumulated success and non-short-circuit execution, including empty named tags, are compared. Root holders, named children, tag lists, mixed inline/named lists, namespace shorthand, unknown names and unselected malformed children are compared. Registry-bound fill-layer, single-block replacement and scattered-ore states execute through named roots, nested tags and composed placement. Registry-bound matching-block/fluid predicates also execute through filters, ordered volumes, environment scans and composed named features against the mutable world, including a flowing-water fill followed by repeated fluid-filtered replacement. Actual feature algorithms, nested placement, ordered world mutations, rejected writes, partial failures and direct and WorldgenRandom-wrapped legacy/xoroshiro streams execute through the same mutable world transport. Rust expands requested immutable resource roots with bounded dependency/node traversal; unused resources, cyclic references, registry reload/lifecycle, encoding, all feature algorithms and complete world generation remain outside this comparison."}


    lab.write_json(report_path,report);print(f"Scoped feature-catalog parity passed: {report_path}")


if __name__=="__main__":main()
