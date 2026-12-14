import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import App from './App';
afterEach(()=>{cleanup();vi.restoreAllMocks()});
describe('engineering workspace',()=>{
  it('shows API-backed empty state and navigates to sample management',async()=>{
    vi.stubGlobal('fetch',vi.fn(async()=>new Response(JSON.stringify({total_samples:0,completed_assessments:0,simulation_runs:0,optimisation_runs:0,recent_samples:[]}))));
    render(<App/>);
    expect(await screen.findByText(/Evidence in\. Decisions with limits\./)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button',{name:/Feedstock Management/}));
    expect(screen.getByRole('heading',{name:'Create a sample record'})).toBeInTheDocument();
  });
  it('surfaces backend rejection rather than displaying success',async()=>{
    vi.stubGlobal('fetch',vi.fn(async(input:any)=>String(input).includes('/dashboard/summary')?new Response('{}'):
      new Response(JSON.stringify({error:{message:'Measurement units are invalid'}}),{status:422})));
    render(<App/>); fireEvent.click(within(screen.getByRole('navigation')).getByRole('button',{name:/Pretreatment Planning/}));
    fireEvent.click(screen.getByRole('button',{name:'Run analysis'}));
    expect(await screen.findByRole('alert')).toHaveTextContent('Measurement units are invalid');
  });
  it('shows a pending request and then the backend partial result',async()=>{
    let finish:(value:Response)=>void=()=>{};
    vi.stubGlobal('fetch',vi.fn(()=>new Promise<Response>(resolve=>{finish=resolve})));
    render(<App/>); fireEvent.click(within(screen.getByRole('navigation')).getByRole('button',{name:/Conversion Modelling/}));
    fireEvent.click(screen.getByRole('button',{name:'Run analysis'}));
    expect(screen.getByRole('button',{name:'Running…'})).toBeDisabled();
    finish(new Response(JSON.stringify({status:'insufficient_data',conversion_model_status:'not_modelled'})));
    expect(await screen.findByText('insufficient data')).toBeInTheDocument();
  });
  it('does not report an empty file upload as successful',()=>{
    vi.stubGlobal('fetch',vi.fn(async()=>new Response('{}')));
    render(<App/>); fireEvent.click(within(screen.getByRole('navigation')).getByRole('button',{name:/Data Ingestion/}));
    expect(screen.getByRole('button',{name:'Validate & import'})).toBeDisabled();
    expect(screen.getByText('Choose measurement file')).toBeInTheDocument();
  });
  it('separates synthetic and orphan activity from registered real counters',async()=>{
    vi.stubGlobal('fetch',vi.fn(async(input:any)=>String(input).includes('/dashboard/summary')?new Response(JSON.stringify({
      total_samples:0,completed_assessments:0,available_diffraction_results:0,available_composition_results:0,simulation_runs:0,optimisation_runs:0,
      recent_samples:[],recent_activity:[],synthetic_demo:{counters:{samples:1,workflows:2},recent_activity:[]},
      orphaned:{artifact_count:3,counters:{technical_reports:3},recent_activity:[]}})):new Response(JSON.stringify({samples:[]}))));
    render(<App/>);
    expect(await screen.findByText('Synthetic/demo samples')).toBeInTheDocument();
    expect(screen.getByText('Unassociated artifacts')).toBeInTheDocument();
    expect(screen.getByText('Separate development activity')).toBeInTheDocument();
    expect(screen.getByText('LEGACY / UNASSOCIATED')).toBeInTheDocument();
    expect(screen.getByText('No registered real samples. Synthetic and orphaned history is shown separately below.')).toBeInTheDocument();
  });
});
